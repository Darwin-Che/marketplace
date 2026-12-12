# Marketplace

A marketplace monorepo with Next.js, FastAPI, PostgreSQL, Caddy, and Dozzle.

## Quick start

Install Docker with Compose and Make, then run from the repository root:

```sh
make local
```

No local environment file is needed. Open [the app](http://localhost:8080),
[API docs](http://localhost:8080/api/docs), or [container logs](http://localhost:8080/ops/).
Frontend source changes refresh automatically.

Stop the stack while preserving database data:

```sh
make delete
```

## Guides

- [Local development](doc/local-dev.md): configuration, hot reload, commands, and troubleshooting.
- [GCE deployment](doc/gce.md): VM setup, secrets, HTTPS, deployment pipeline, and operations.

