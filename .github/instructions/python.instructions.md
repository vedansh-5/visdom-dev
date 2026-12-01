---
applyTo: "gateway/**/*.py"
---

- Python 3.12, ruff with a 120 character line limit (`gateway/pyproject.toml`).
- Routes go in `gateway/app/routers/`, business rules beside them in `gateway/app/`.
- A model change needs an Alembic migration: `.agents/skills/add-migration/SKILL.md`.
- Staff console code: `.agents/skills/staff-console-view/SKILL.md`.
- New behaviour gets a pytest test in `gateway/tests/`.
