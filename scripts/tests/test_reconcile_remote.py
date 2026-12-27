"""Exercise the real reconciler with isolated state and fake external commands."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[2]
ENTRYPOINT = ROOT / "scripts/reconcile-remote.sh"
SHA = "a" * 40

STUB = r'''
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys
import time

tool = Path(sys.argv[0]).name
args = sys.argv[1:]

def record(stage):
    with open(os.environ["STUB_LOG"], "a") as log:
        log.write(json.dumps({"tool": tool, "stage": stage, "args": args}) + "\n")
    if os.environ.get("STUB_FAIL") == stage:
        sys.exit(17)

if tool == "flock":
    try:
        fcntl.flock(int(args[-1]), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit(1)
elif tool == "git":
    stage = args[2]
    record(stage)
    if stage == "rev-parse":
        print(os.environ["STUB_SHA"])
    elif stage == "reset" and os.environ.get("STUB_REFRESH_HELPER"):
        helper = Path(os.environ["MARKETPLACE_REPO_DIR"]) / "scripts/remote/deploy.sh"
        helper.write_text('log "Loaded deployment helper from desired revision"\n' + helper.read_text())
elif tool == "sha256sum":
    record("hash")
    print(hashlib.sha256(Path(args[0]).read_bytes()).hexdigest() + "  " + args[0])
elif tool == "docker":
    verb = next(arg for arg in args if arg in ("config", "pull", "build", "up", "run"))
    stage = "migrate" if verb == "run" else verb
    if verb == "up":
        stage = "database" if args[-1] == "postgres" else "application"
    record(stage)
    gate = os.environ.get("STUB_BUILD_GATE")
    if stage == "build" and gate:
        deadline = time.monotonic() + 8
        while not Path(gate).exists():
            if time.monotonic() > deadline:
                sys.exit(18)
            time.sleep(0.02)
else:
    raise AssertionError(tool)
'''


class ReconcileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="marketplace deploy ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / "repository"
        (self.repo / ".git").mkdir(parents=True)
        shutil.copytree(ROOT / "scripts/remote", self.repo / "scripts/remote")
        self.state = self.root / "state"
        self.state.mkdir()
        self.env_file = self.root / "remote.env"
        self.env_file.write_text("POSTGRES_PASSWORD=fixture-only\n")
        self.trace = self.root / "commands.jsonl"
        binary_dir = self.root / "bin"
        binary_dir.mkdir()
        for tool in ("docker", "git", "flock", "sha256sum"):
            executable = binary_dir / tool
            executable.write_text(f"#!{sys.executable}\n" + STUB)
            executable.chmod(0o755)
        self.env = dict(os.environ,
            PATH=str(binary_dir) + os.pathsep + os.environ["PATH"],
            MARKETPLACE_REPO_DIR=str(self.repo),
            MARKETPLACE_ENV_FILE=str(self.env_file),
            MARKETPLACE_STATE_DIR=str(self.state),
            MARKETPLACE_RUNTIME_DIR=str(self.root / "runtime"),
            MARKETPLACE_DEPLOY_BRANCH="deploy",
            STUB_LOG=str(self.trace),
            STUB_SHA=SHA,
        )

    def run_reconcile(self, **overrides):
        return subprocess.run(
            ["bash", str(ENTRYPOINT)], env=self.env | overrides,
            capture_output=True, text=True, timeout=12,
        )

    def commands(self, tool=None):
        events = [json.loads(line) for line in self.trace.read_text().splitlines()] if self.trace.exists() else []
        return [event for event in events if tool is None or event["tool"] == tool]

    def write_state(self, sha=SHA, strategy="3", env_hash=None):
        if env_hash is None:
            env_hash = hashlib.sha256(self.env_file.read_bytes()).hexdigest()
        for name, value in (("deployed-sha", sha), ("deployed-env-sha", env_hash), ("deployed-strategy-version", strategy)):
            (self.state / name).write_text(value + "\n")

    def state_snapshot(self):
        return {path.name: path.read_text() for path in self.state.iterdir()}

    def test_changed_release_builds_and_migrates_before_replacing_application(self):
        result = self.run_reconcile()
        self.assertEqual(result.returncode, 0, result.stderr)
        commands = self.commands("docker")
        self.assertEqual([command["stage"] for command in commands], ["config", "pull", "build", "database", "migrate", "application"])
        self.assertIn("--ignore-buildable", commands[1]["args"])
        self.assertIn("--pull", commands[2]["args"])
        self.assertNotIn("--force-recreate", commands[3]["args"])
        self.assertIn("--wait", commands[3]["args"])
        self.assertEqual(commands[4]["args"][-6:], ["marketplace", "python", "-m", "alembic", "upgrade", "head"])
        for flag in ("--no-deps", "--rm", "--interactive=false"):
            self.assertIn(flag, commands[4]["args"])
        self.assertEqual(commands[4]["args"][commands[4]["args"].index("--pull") + 1], "never")
        self.assertIn("--force-recreate", commands[5]["args"])
        self.assertEqual(commands[5]["args"][-5:], ["web", "marketplace", "embeddings", "caddy", "dozzle"])
        self.assertEqual((self.state / "deployed-sha").read_text().strip(), SHA)
        self.assertEqual((self.state / "deployed-strategy-version").read_text().strip(), "3")
        self.assertEqual((self.state / "deployed-env-sha").read_text().strip(), hashlib.sha256(self.env_file.read_bytes()).hexdigest())
        self.assertEqual(len(self.state_snapshot()), 3)
        for command in commands:
            self.assertEqual(command["args"][:9], [
                "compose", "--project-directory", str(self.repo),
                "--env-file", str(self.env_file),
                "-f", str(self.repo / "compose.yaml"),
                "-f", str(self.repo / "compose.remote.yaml"),
            ])

    def test_unchanged_release_repairs_runtime_without_build_migration_or_forced_restart(self):
        self.write_state()
        result = self.run_reconcile()
        self.assertEqual(result.returncode, 0, result.stderr)
        commands = self.commands("docker")
        self.assertEqual([command["stage"] for command in commands], ["config", "database", "application"])
        self.assertNotIn("--force-recreate", commands[-1]["args"])
        self.assertIn("embeddings", commands[-1]["args"])
        self.assertNotIn("reset", [command["stage"] for command in self.commands("git")])

    def test_environment_change_triggers_migration(self):
        self.write_state()
        self.env_file.write_text("POSTGRES_PASSWORD=changed-fixture\n")
        result = self.run_reconcile()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("migrate", [command["stage"] for command in self.commands("docker")])

    def test_strategy_change_triggers_migration(self):
        self.write_state(strategy="2")
        result = self.run_reconcile()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("migrate", [command["stage"] for command in self.commands("docker")])

    def test_each_compose_failure_stops_later_steps_and_preserves_success_markers(self):
        stages = ["config", "pull", "build", "database", "migrate", "application"]
        for index, stage in enumerate(stages):
            with self.subTest(stage=stage):
                self.trace.unlink(missing_ok=True)
                self.write_state(sha="b" * 40)
                before = self.state_snapshot()
                result = self.run_reconcile(STUB_FAIL=stage)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.state_snapshot(), before)
                self.assertEqual([command["stage"] for command in self.commands("docker")], stages[:index + 1])
                self.assertNotIn("Successfully deployed", result.stdout)

    def test_git_and_hash_failures_stop_before_compose(self):
        for stage in ("fetch", "rev-parse", "reset", "hash"):
            with self.subTest(stage=stage):
                self.trace.unlink(missing_ok=True)
                result = self.run_reconcile(STUB_FAIL=stage)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.commands("docker"), [])
                self.assertEqual(self.state_snapshot(), {})

    def test_failed_first_migration_does_not_mark_deployment_successful(self):
        result = self.run_reconcile(STUB_FAIL="migrate")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.state_snapshot(), {})
        self.assertNotIn("application", [command["stage"] for command in self.commands("docker")])

    def test_lock_file_errors_fail_without_deploying(self):
        (self.root / "runtime/reconcile.lock").mkdir(parents=True)
        result = self.run_reconcile()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Could not open reconciliation lock", result.stdout)
        self.assertEqual(self.commands(), [])

    def test_deployment_helpers_are_loaded_after_checkout(self):
        result = self.run_reconcile(STUB_REFRESH_HELPER="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Loaded deployment helper from desired revision", result.stdout)

    def test_missing_environment_file_stops_before_git_and_compose(self):
        self.env_file.unlink()
        result = self.run_reconcile()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Environment file is not readable", result.stdout)
        self.assertEqual(self.commands(), [])

    def test_lock_prevents_a_second_reconciliation(self):
        gate = self.root / "continue-build"
        first = subprocess.Popen(
            ["bash", str(ENTRYPOINT)], env=self.env | {"STUB_BUILD_GATE": str(gate)},
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            deadline = time.monotonic() + 6
            while "build" not in [command["stage"] for command in self.commands("docker")]:
                if time.monotonic() > deadline or first.poll() is not None:
                    self.fail("First deployment did not reach the build step")
                time.sleep(0.02)
            before = self.commands()
            second = self.run_reconcile()
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertIn("Another reconciliation is already running", second.stdout)
            self.assertEqual(self.commands(), before)
        finally:
            gate.touch()
            stdout, stderr = first.communicate(timeout=8)
        self.assertEqual(first.returncode, 0, stdout + stderr)
