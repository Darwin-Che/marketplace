import json
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.request_logging import RequestLatencyMiddleware


class RequestLatencyTests(unittest.IsolatedAsyncioTestCase):
    async def test_streamed_response_logs_once_after_all_chunks(self):
        messages = [
            {"type": "http.response.start", "status": 200, "headers": []},
            {"type": "http.response.body", "body": b"one", "more_body": True},
            {"type": "http.response.body", "body": b"two", "more_body": False},
        ]

        async def application(scope, receive, send):
            for message in messages:
                await send(message)
                logger.info.assert_not_called()

        scope = {
            "type": "http",
            "method": "GET",
            "path": "/api/listings",
            "query_string": b"secret=do-not-log",
        }
        send = AsyncMock()
        with (
            patch("app.request_logging.logger") as logger,
            patch("app.request_logging.perf_counter", side_effect=[1, 1.025]),
        ):
            await RequestLatencyMiddleware(application)(scope, AsyncMock(), send)
        self.assertEqual([call.args[0] for call in send.await_args_list], messages)
        logger.info.assert_called_once()
        self.assertEqual(
            json.loads(logger.info.call_args.args[0]),
            {
                "event": "request_latency",
                "method": "GET",
                "path": "/api/listings",
                "status": 200,
                "duration_ms": 25.0,
                "outcome": "success",
            },
        )

    async def test_exceptions_are_logged_and_propagated(self):
        for started in (False, True):
            with self.subTest(response_started=started):
                failure = RuntimeError("private error details")

                async def application(scope, receive, send):
                    if started:
                        await send(
                            {
                                "type": "http.response.start",
                                "status": 200,
                                "headers": [],
                            }
                        )
                    raise failure

                with (
                    patch("app.request_logging.logger") as logger,
                    self.assertRaises(RuntimeError) as caught,
                ):
                    await RequestLatencyMiddleware(application)(
                        {"type": "http", "method": "GET", "path": "/fail"},
                        AsyncMock(),
                        AsyncMock(),
                    )
                self.assertIs(caught.exception, failure)
                logger.info.assert_called_once()
                entry = json.loads(logger.info.call_args.args[0])
                self.assertEqual(entry["status"], 200 if started else 500)
                self.assertEqual(entry["outcome"], "error")
                self.assertNotIn("private error details", logger.info.call_args.args[0])

    async def test_non_http_scopes_pass_through_without_logging(self):
        for scope_type in ("lifespan", "websocket"):
            with self.subTest(scope_type=scope_type):
                application, receive, send = AsyncMock(), AsyncMock(), AsyncMock()
                scope = {"type": scope_type}
                with patch("app.request_logging.logger") as logger:
                    await RequestLatencyMiddleware(application)(scope, receive, send)
                application.assert_awaited_once_with(scope, receive, send)
                logger.info.assert_not_called()


class ApplicationLatencyTests(unittest.TestCase):
    def test_application_logs_success_and_http_errors_without_queries(self):
        # No lifespan context is needed for these database-independent endpoints.
        client = TestClient(app, root_path="/api")
        for path, status in (("/api/hello", 200), ("/api/missing", 404)):
            with (
                self.subTest(path=path),
                self.assertLogs("uvicorn.error.latency", level="INFO") as logs,
            ):
                response = client.get(path + "?secret=do-not-log")
            self.assertEqual(response.status_code, status)
            self.assertEqual(len(logs.records), 1)
            entry = json.loads(logs.records[0].getMessage())
            self.assertEqual(entry["status"], status)
            self.assertEqual(entry["path"], path)
            self.assertGreaterEqual(entry["duration_ms"], 0)
            self.assertEqual(entry["outcome"], "success" if status == 200 else "error")
            self.assertNotIn("secret", logs.records[0].getMessage())
