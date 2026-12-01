---
name: dayweave-development
description: Develop and verify the DayWeave.ai monorepo (FastAPI + PostgreSQL backend and Next.js frontend). Use when adding or changing features, running backend or frontend checks, or updating public documentation for DayWeave. Covers shipped capabilities, safety rules and exact verification commands.
---

# DayWeave development

DayWeave is a monorepo with two projects. Work in the correct directory and keep their conventions:

- `backend/day-waeve-server`: Python 3.14, uv, FastAPI, SQLAlchemy Async, PostgreSQL, Alembic, self-built Agent Runtime.
- `web/day-weave-app`: Next.js App Router, React, TypeScript, Tailwind, pnpm.

## 1. Read before editing

1. `AGENTS.md` at the repository root — entry rules, boundaries and check commands.
2. `docs/architecture.md`, `docs/business-rules.md`, `docs/engineering-standards.md`.
3. `web/day-weave-app/AGENTS.md` for frontend work.

Check `git status` first. Preserve existing uncommitted and untracked work; never discard or overwrite it. Do not rename, delete or nest `.git` directories unless the user explicitly asked for a repository restructure.

## 2. Scope and capability boundary

Shipped today:

- FastAPI endpoints for authentication, tasks, calendar events, time blocks and agenda queries, scoped to the authenticated user.
- Deterministic manual scheduling inside a user-chosen window; conflicts return HTTP 409.
- An Agent Runtime library with one **read-only** `get_task` tool. No HTTP route calls the runtime.
- A development-only chat (小谱) text adapter that cannot read or change tasks.

Not shipped; do not implement or document as available without an explicit new task:

- Automatic scheduling, task splitting, conflict replanning, execution recovery.
- Agent business write tools.
- Public API, SDK or MCP endpoint for external agents.

Do not change core business semantics, existing routes, transaction boundaries or migrations unless the task explicitly requires it.

## 3. Backend rules

- HTTP handlers and agent handlers depend on business `Protocol`s; services depend on data-access `Protocol`s. Declare interfaces under `app/protocol/` as `*_protocol.py`.
- `app/composition.py` wires one session per business operation. Services own transactions. Pass only the values a scheduling calculation needs.
- Multi-word Python filenames use `snake_case`. Keep existing public DTO class names so OpenAPI components stay stable.
- Validation errors must not reflect sensitive inputs. The global handler is `app/api/validation_errors.py`; keep password, token, secret and credential inputs redacted.

## 4. Frontend rules

- `app/` composes features; features own their components, hooks, API clients and types. Keep server-only requests, credentials and provider access in server modules.
- Browser requests go to same-origin `/api/*`; the BFF calls FastAPI `/api/v1/*`. Preserve origin checks, session cookies and error semantics.
- Do not add routes duplicating `app/llms.txt/`, `robots.ts` or `sitemap.ts`. `SITE_URL` must be an HTTPS origin; public pages are indexed only when it is set.

## 5. Verification

Run checks from the project directories:

```sh
cd backend/day-waeve-server
uv run --locked pytest
uv run --locked pyrefly check app tests scripts
uv run --locked python -m compileall -q app tests alembic scripts
```

Integration tests require a local PostgreSQL database named `dayweave_test` with migrations applied. See `docs/local-development.md`.

```sh
cd web/day-weave-app
pnpm lint
pnpm exec next typegen
pnpm exec tsc --noEmit --incremental false
node --test tests/*.test.mjs
pnpm build
```

## 6. Security and publication

- Never commit `.env`, `.env.local` or provider credentials. Use the `.env.example` files as templates.
- Do not publish internal reports, screenshots in `outputs/`, stale test counts or placeholder links as product facts.
- Keep `README.md`, `llms.txt`, `docs/agent-guide.md` and this skill in sync with actual behavior. `llms.txt` is a documentation index, not a ranking mechanism.
- To let external agents call DayWeave, design a real authenticated API or MCP service first; there is none today.
