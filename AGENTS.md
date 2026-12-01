# Visdom Dev: guide for coding agents

This is the one source of project rules for every coding agent (Claude Code,
Codex, Cursor, Copilot, Gemini and others). The tool-specific files
(`CLAUDE.md`, `GEMINI.md`, `.cursorrules`, `.github/copilot-instructions.md`)
only point here. Change rules in this file, never in those.

Read before any task:

1. This file.
2. [`ARCHITECTURE.md`](ARCHITECTURE.md): the pieces, request paths, data, decisions and known gaps.
3. [`CONTRIBUTING.md`](CONTRIBUTING.md): pull request rules, tests, migrations, lint.
4. The skill in [`.agents/skills/`](.agents/skills/) that matches the task, if one does.

## What this is

Visdom Dev is the hosted control plane for [visdom](https://github.com/fossasia/visdom).

| Piece | Where | Stack |
|---|---|---|
| Gateway: accounts, workspaces, keys, plans, usage, Stripe | `gateway/` | FastAPI, SQLAlchemy, Alembic, Postgres, Python 3.12 |
| Staff console at `/admin` | `gateway/app/admin/` | sqladmin with Jinja templates |
| Dashboard, start page, pricing, legal pages | `frontend/` | React with Vite, Node 22 |
| Proxy | `nginx/`, `deploy/` | nginx, sharding workspaces across visdom instances |
| visdom itself | separate repo, `fossasia/visdom` dev branch | Tornado |

## Commands

These are the checks CI runs. Run the ones for the side you changed before
calling a change done.

| Side | Command, from that folder |
|---|---|
| Gateway lint | `ruff check .` |
| Gateway tests | `pytest tests/ -v` |
| Migrations | `alembic upgrade head`, then `python scripts/check_migration_drift.py` |
| Frontend lint | `npm run lint` |
| Frontend tests | `npm test` |
| Frontend build | `npm run build` |

## Rules

1. **Small changes.** One concern per pull request. Do not refactor code the
   task does not need.
2. **Every model change has a migration.** Models must declare every column
   the database has, or the drift check fails. See
   [`.agents/skills/add-migration`](.agents/skills/add-migration/SKILL.md).
3. **New source files start with the copyright header**,
   `Copyright 2017-present, The Visdom Authors`, in the style of their
   neighbours. Never remove one.
4. **No new comments** unless they explain a constraint the code cannot. No
   commented-out code.
5. **Limits are checked at creation, never retroactively.** Lowering a limit
   must not break an account already over it. Plan limits live in
   `gateway/app/billing.py`; checks in `gateway/app/usage.py`.
6. **Staff console changes are permission-checked and audited.** Visibility
   and actions per role come from `gateway/app/admin/roles.py`; every change a
   staff member makes leaves an `AdminAction` row, worded by
   `gateway/app/admin/wording.py`. See
   [`.agents/skills/staff-console-view`](.agents/skills/staff-console-view/SKILL.md).
7. **No card data on our side.** Anything about payments goes through
   `gateway/app/payments.py` and Stripe's hosted pages.
8. **No new colours, fonts or radii as raw values.** Use the tokens of the
   surface you are in. See [`.agents/skills/ui-tokens`](.agents/skills/ui-tokens/SKILL.md).
9. **Screen changes need screenshots** in the pull request description.
10. **Never commit secrets** or a real `.env`. Examples go in `.env.example`
    and `.env.docker.example`.
11. **Commits are signed off** (`git commit -s`).
12. **You must understand and be able to explain every line you submit.**
    This is the project's AI usage rule, from `CONTRIBUTING.md`.

## Writing

User-facing text, docs and pull request descriptions are plain, short and
specific. Say what changed and why. No marketing words, no emoji, no tool
attribution lines.
