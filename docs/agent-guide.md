# DayWeave Agent Guide

This document describes how AI coding agents should work on the DayWeave repository. It describes shipped behavior only; items on the roadmap are marked as such and must not be presented as available features.

## Start here

Read these files before changing code:

1. `AGENTS.md` at the repository root — engineering entry rules and check commands.
2. `docs/architecture.md` — module layout, dependency rules, transaction ownership and the BFF boundary.
3. `docs/business-rules.md` — domain invariants and the confirmed-but-unimplemented MVP rules.
4. `docs/engineering-standards.md` — naming, layering, API and validation conventions.
5. `web/day-weave-app/AGENTS.md` — frontend-specific rules.

## What actually exists

- **Backend**: FastAPI, SQLAlchemy Async, PostgreSQL and Alembic under `backend/day-waeve-server`. HTTP endpoints cover authentication, tasks, calendar events, time blocks and agenda queries. Task write endpoints are idempotent and scoped to the authenticated user.
- **Manual scheduling**: a deterministic scheduler finds the earliest valid block inside a user-chosen window while respecting hard constraints. Changing a hard constraint may invalidate a schedule; conflicts are returned as HTTP 409.
- **Agent Runtime**: a self-built library under `backend/day-waeve-server/app/agent/`. It runs an LLM tool-calling loop with authorization checks, context validation, budget policy, cancellation and an OpenAI-compatible Responses gateway.
- **Tools**: exactly one tool is registered, `get_task`. It is a read-only query by task ID scoped to the trusted user. There are no write tools.
- **Chat (小谱)**: a development-only text adapter in the Next.js app. It calls the OpenAI Responses API directly, is enabled only when `NODE_ENV=development` and a model is configured, and explicitly cannot read or change tasks or calendar events.

## What does not exist

- No HTTP route invokes `AgentRuntime.run`; the runtime is a library, not a web service.
- No public API, SDK or MCP endpoint for external agents. Do not document one or fabricate tool names.
- No automatic scheduling, conflict replanning, execution recovery or splitting of tasks. These are roadmap items in `docs/business-rules.md`.
- No agent business write tools. The chat adapter is not connected to the Python runtime.

## How to make changes safely

- Preserve the existing working tree. Do not discard or overwrite uncommitted user changes; check `git status` first.
- Keep the dependency direction: HTTP handlers and agent handlers use business `Protocol`s; services use data-access `Protocol`s. `app/composition.py` wires a single session per operation; services own transactions.
- Keep request/response schemas, routes, transaction boundaries and database migrations stable unless the task explicitly requires a change.
- Run checks from each project directory. Backend: `uv run --locked pytest`, `uv run --locked pyrefly check app tests scripts`, `uv run --locked python -m compileall -q app tests alembic scripts`. Frontend: `pnpm lint`, `pnpm exec next typegen`, `pnpm exec tsc --noEmit --incremental false`, `node --test tests/*.test.mjs`, `pnpm build`.
- Integration tests need a local PostgreSQL database named `dayweave_test` with migrations applied. See `docs/local-development.md`.
- Never commit `.env`, `.env.local` or credentials. Validation errors must not reflect sensitive inputs such as passwords or tokens; see `app/api/validation_errors.py`.

## Documentation entry points

The repository root contains `llms.txt` as a documentation index, and `.agents/skills/dayweave-development/SKILL.md` as a single Agent Skills entry point. The website also serves `/llms.txt`, which lists public pages plus links to these repository documents. `llms.txt` is an index proposal, not a ranking or recommendation mechanism.
