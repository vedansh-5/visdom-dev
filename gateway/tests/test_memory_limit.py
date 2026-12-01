# Copyright 2017-present, The Visdom Authors
"""Each workspace's memory limit, sent to visdom with every resolve.

Visdom holds a workspace to this many bytes in memory, dropping idle
environments and then refusing new plots. The limit comes from the owner's
plan, since the owner's plan is the one paying, and no plan or bypass makes it
unlimited: with none set, visdom falls back to its own default.
"""
from app import bypass
from app.models import Plan, User
from app.usage import MEGABYTE

RESOLVE = "/api/v1/visdom/resolve"
RESOLVE_SESSION = "/api/v1/visdom/resolve-session"
KEYS = "/api/v1/keys"


def _record(db, user):
    return db.query(User).filter(User.email == user["email"]).first()


def _on_plan(db, user, tier):
    _record(db, user).tier = tier
    db.commit()


def _memory_limit(client, user, workspace):
    created = client.post(
        KEYS,
        json={"name": "writer", "scope": "workspace", "workspace_ids": [workspace["id"]]},
        headers=user["headers"],
    )
    assert created.status_code == 201, created.text
    answer = client.post(
        RESOLVE,
        json={"workspace_slug": workspace["slug"]},
        headers={"X-API-KEY": created.json()["raw_key"]},
    )
    assert answer.status_code == 200, answer.text
    return answer.json()["memory_limit"]


def test_the_plans_list_includes_the_memory_limit(client):
    plans = {plan["id"]: plan for plan in client.get("/api/v1/billing/plans").json()}

    assert plans["free"]["limits"]["workspace_memory_mb"] == 512
    assert plans["enterprise"]["limits"]["workspace_memory_mb"] == 2048


def test_a_free_workspace_gets_the_free_plans_memory(client, make_user, make_workspace, db_session):
    owner = make_user()
    ws = make_workspace(owner)
    _on_plan(db_session, owner, "free")

    assert _memory_limit(client, owner, ws) == 512 * MEGABYTE


def test_a_pro_workspace_gets_more(client, make_user, make_workspace, db_session):
    owner = make_user()
    ws = make_workspace(owner)
    _on_plan(db_session, owner, "pro")

    assert _memory_limit(client, owner, ws) == 1024 * MEGABYTE


def test_the_browser_path_sends_the_same_limit(client, make_user, make_workspace, db_session):
    owner = make_user()
    ws = make_workspace(owner)
    _on_plan(db_session, owner, "free")

    answer = client.post(RESOLVE_SESSION, json={"workspace_slug": ws["slug"]}, headers=owner["headers"])

    assert answer.status_code == 200, answer.text
    assert answer.json()["memory_limit"] == 512 * MEGABYTE


def test_a_bypass_does_not_make_memory_unlimited(client, make_user, make_workspace, db_session):
    owner = make_user()
    ws = make_workspace(owner)
    _on_plan(db_session, owner, "free")
    bypass.set_for_account(db_session, _record(db_session, owner), True)
    db_session.commit()

    assert _memory_limit(client, owner, ws) == 512 * MEGABYTE


def test_a_plan_without_a_memory_limit_leaves_it_to_visdom(client, make_user, make_workspace, db_session):
    plan = db_session.get(Plan, "free")
    plan.limits = {**plan.limits, "workspace_memory_mb": None}
    db_session.commit()
    owner = make_user()
    ws = make_workspace(owner)
    _on_plan(db_session, owner, "free")

    assert _memory_limit(client, owner, ws) is None

