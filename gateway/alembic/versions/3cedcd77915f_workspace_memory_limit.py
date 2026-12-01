# Copyright 2017-present, The Visdom Authors
"""workspace memory limit

Revision ID: 3cedcd77915f
Revises: c7d4a9b10e62
Create Date: 2026-12-01

"""
import json
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '3cedcd77915f'
down_revision: Union[str, Sequence[str], None] = 'c7d4a9b10e62'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_MEMORY_MB = {"free": 512, "pro": 1024, "enterprise": 2048}
_OTHER_PLANS_MB = 512


def _plans(bind):
    return bind.execute(sa.text("SELECT id, limits FROM plans")).fetchall()


def _load(value):
    return json.loads(value) if isinstance(value, str) else (value or {})


def _save(bind, plan_id, limits):
    bind.execute(
        sa.text("UPDATE plans SET limits = :limits WHERE id = :id"),
        {"limits": json.dumps(limits), "id": plan_id},
    )


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    for plan_id, limits in _plans(bind):
        limits = _load(limits)
        if "workspace_memory_mb" not in limits:
            limits["workspace_memory_mb"] = _MEMORY_MB.get(plan_id, _OTHER_PLANS_MB)
            _save(bind, plan_id, limits)


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    for plan_id, limits in _plans(bind):
        limits = _load(limits)
        if "workspace_memory_mb" in limits:
            del limits["workspace_memory_mb"]
            _save(bind, plan_id, limits)
