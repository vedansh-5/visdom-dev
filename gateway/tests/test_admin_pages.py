# Copyright 2017-present, The Visdom Authors
"""The admin panel's pages render.

The panel is templates plus formatters, and neither is exercised by the rest of
the suite: a template that does not parse, or a formatter that raises on a row
it was not expecting, ships and is found by whoever opens the page. These are
deliberately shallow. They ask for each page and check it came back, which is
the failure that was going unnoticed.
"""
import logging
import threading
import time
import uuid

import pytest
from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker
from starlette.testclient import TestClient

from app.admin import panel
from app.models import AdminUser, APIKey, Membership, User, Workspace, WorkspaceInvite, utcnow
from app.security import get_password_hash

PAGES = [
    ("/admin/", "the overview"),
    ("/admin/user/list", "users"),
    ("/admin/workspace/list", "workspaces"),
    ("/admin/membership/list", "memberships"),
    ("/admin/api-key/list", "api keys"),
    ("/admin/workspace-invite/list", "invites"),
    ("/admin/shared-link/list", "shared links"),
    ("/admin/admin-user/list", "staff accounts"),
    ("/admin/admin-action/list", "the audit trail"),
    ("/admin/janitor", "the cleanup page"),
    ("/admin/account-trash", "the account trash"),
    ("/admin/permissions", "the permissions page"),
    ("/admin/limit-bypass", "the limit bypass page"),
]


@pytest.fixture
def admin_client(db_session, monkeypatch):
    """A signed-in superadmin, and a session whose writes the panel can see.

    The engine comes from the session fixture rather than by importing conftest,
    which under pytest would load a second copy of that module with its own
    in-memory database and none of the tables in it.

    Rows for these tests are written through ``staff_db`` and committed, because
    sqladmin opens its own sessions and cannot see anything still sitting in the
    fixture's transaction.
    """
    bind = db_session.get_bind()
    engine = getattr(bind, "engine", bind)
    staff_sessions = sessionmaker(bind=engine)
    monkeypatch.setattr(panel, "SessionLocal", staff_sessions)
    monkeypatch.setattr(panel, "engine", engine)
    from app.admin import usage_view

    monkeypatch.setattr(usage_view, "SessionLocal", staff_sessions)

    staff_db = staff_sessions()
    staff_db.add(
        AdminUser(
            id=uuid.uuid4(),
            email="staff@example.com",
            password_hash=get_password_hash("staffpassword"),
            role="superadmin",
            is_active=True,
        )
    )
    staff_db.commit()

    app = FastAPI()
    panel.mount_admin(app, secret_key="test-secret-for-the-admin-session")
    with TestClient(app) as client:
        signed_in = client.post(
            "/admin/login",
            data={"username": "staff@example.com", "password": "staffpassword"},
            follow_redirects=False,
        )
        assert signed_in.status_code in (302, 303), signed_in.text
        client.staff_db = staff_db
        yield client
    staff_db.close()


@pytest.mark.parametrize("path,what", PAGES)
def test_every_admin_page_renders(admin_client, path, what):
    response = admin_client.get(path, follow_redirects=False)
    assert response.status_code == 200, f"{what} at {path}: {response.status_code}"
    assert response.text.strip(), f"{what} rendered nothing"


def test_the_workspace_pages_render_with_a_workspace_in_every_standing(admin_client):
    """The standing formatter reads two columns and a cached activity lookup, so
    a workspace in each state is what actually exercises it."""
    import datetime

    db = admin_client.staff_db
    now = datetime.datetime.now(datetime.timezone.utc)
    ordinary = Workspace(id=uuid.uuid4(), name="Ordinary", slug="ordinary")
    db.add_all(
        [
            ordinary,
            Workspace(id=uuid.uuid4(), name="Stopped", slug="stopped", is_active=False),
            Workspace(
                id=uuid.uuid4(),
                name="Binned",
                slug="binned",
                trashed_at=now - datetime.timedelta(days=45),
            ),
        ]
    )
    db.commit()

    listing = admin_client.get("/admin/workspace/list", follow_redirects=False)
    assert listing.status_code == 200
    assert "suspended" in listing.text
    assert "in trash" in listing.text

    detail = admin_client.get(
        f"/admin/workspace/details/{ordinary.id}", follow_redirects=False
    )
    assert detail.status_code == 200

    cleanup = admin_client.get("/admin/janitor", follow_redirects=False)
    assert cleanup.status_code == 200
    assert "due for purge" in cleanup.text


def test_the_audit_trail_names_what_was_changed(admin_client):
    """A bare row id says a workspace was suspended without saying which one."""
    from app.models import AdminAction

    db = admin_client.staff_db
    workspace = Workspace(id=uuid.uuid4(), name="Named", slug="named-one")
    db.add(workspace)
    db.add(
        AdminAction(
            id=uuid.uuid4(),
            admin_email="staff@example.com",
            action="edit",
            model="Workspace",
            row_id=str(workspace.id),
            changes={"is_active": False},
        )
    )
    db.commit()

    trail = admin_client.get("/admin/admin-action/list", follow_redirects=False)
    assert trail.status_code == 200
    assert "named-one" in trail.text


def test_the_audit_trail_still_renders_once_the_row_is_gone(admin_client):
    """An entry outlives what it describes, which is the point of keeping one."""
    from app.models import AdminAction

    db = admin_client.staff_db
    db.add(
        AdminAction(
            id=uuid.uuid4(),
            admin_email="staff@example.com",
            action="delete",
            model="Workspace",
            row_id=str(uuid.uuid4()),
            changes={"purged_from_trash": "long-gone"},
        )
    )
    db.commit()

    trail = admin_client.get("/admin/admin-action/list", follow_redirects=False)
    assert trail.status_code == 200
    assert "Deleted workspace long-gone for good, from the trash." in trail.text


def test_an_edit_records_only_what_changed_and_reads_as_a_sentence(admin_client):
    from app.models import AdminAction

    db = admin_client.staff_db
    user = _account(db, email="audited-edit@example.com")

    saved = admin_client.post(
        f"/admin/user/edit/{user.id}", data=_user_form(user, tier="pro"), follow_redirects=False
    )
    assert saved.status_code in (302, 303), saved.text

    entry = db.query(AdminAction).filter(AdminAction.row_id == str(user.id)).one()
    assert entry.changes == {"tier": "pro", "was": {"tier": "free"}}
    assert entry.admin_email == "staff@example.com"

    trail = admin_client.get("/admin/admin-action/list").text
    assert "Moved account audited-edit@example.com from the free plan to pro." in trail
    assert "&#34;tier&#34;" not in trail and '"tier"' not in trail


def test_an_edit_that_changes_nothing_is_not_recorded(admin_client):
    from app.models import AdminAction

    db = admin_client.staff_db
    user = _account(db, email="untouched-edit@example.com")

    admin_client.post(f"/admin/user/edit/{user.id}", data=_user_form(user), follow_redirects=False)

    assert db.query(AdminAction).filter(AdminAction.row_id == str(user.id)).count() == 0


def test_an_entry_with_no_staff_member_says_automatic(admin_client):
    from app.models import AdminAction

    db = admin_client.staff_db
    db.add(
        AdminAction(
            id=uuid.uuid4(),
            action="update",
            model="APIKey",
            row_id=str(uuid.uuid4()),
            changes={"is_active": False, "revoked_from": "notice period ended"},
        )
    )
    db.commit()

    trail = admin_client.get("/admin/admin-action/list").text
    assert "automatic" in trail
    assert "(notice period ended)" in trail


@pytest.mark.parametrize("role", ["admin", "support"])
def test_only_a_superadmin_opens_the_audit_trail(admin_client, role):
    db = admin_client.staff_db
    db.add(
        AdminUser(
            id=uuid.uuid4(),
            email=f"{role}-audit@example.com",
            password_hash=get_password_hash("their-staff-password"),
            role=role,
            is_active=True,
        )
    )
    db.commit()
    admin_client.post(
        "/admin/login", data={"username": f"{role}-audit@example.com", "password": "their-staff-password"}
    )

    assert admin_client.get("/admin/admin-action/list", follow_redirects=False).status_code == 403
    assert "Audit trail" not in admin_client.get("/admin/").text


def _instances_answer(monkeypatch, workspaces, answered=True):
    from app.admin import activity

    monkeypatch.setattr(
        activity, "activity_snapshot", lambda timeout=None: {"answered": answered, "workspaces": workspaces}
    )
    monkeypatch.setattr(activity, "_cache", {"at": 0.0, "value": {"answered": False, "workspaces": {}}})


def test_the_workspace_page_reports_the_work_a_workspace_caused(admin_client, monkeypatch):
    """The counters come from the instances, so the page is asked with a known
    answer rather than a live deployment."""

    workspace = Workspace(id=uuid.uuid4(), name="Busy", slug="busy-one")
    admin_client.staff_db.add(workspace)
    admin_client.staff_db.commit()

    _instances_answer(
        monkeypatch,
        {
            str(workspace.id): {
                "viewers": 1,
                "writers": 0,
                "writes": 12,
                "broadcasts": 30,
                "broadcast_bytes": 4096,
            }
        },
    )

    detail = admin_client.get(
        f"/admin/workspace/details/{workspace.id}", follow_redirects=False
    )
    assert detail.status_code == 200
    assert "12 writes" in detail.text
    assert "30 pushes" in detail.text
    assert "4.0 KB" in detail.text


def test_a_workspace_whose_instance_reports_no_counters_says_so(admin_client, monkeypatch):
    """A visdom without the counters should read as unknown rather than as a
    workspace that has done nothing."""

    workspace = Workspace(id=uuid.uuid4(), name="Quiet", slug="quiet-one")
    admin_client.staff_db.add(workspace)
    admin_client.staff_db.commit()

    _instances_answer(monkeypatch, {str(workspace.id): {"viewers": 0}})

    detail = admin_client.get(
        f"/admin/workspace/details/{workspace.id}", follow_redirects=False
    )
    assert detail.status_code == 200
    assert "not reported" in detail.text


def test_a_workspace_no_instance_mentions_has_never_been_written_to(
    admin_client, monkeypatch
):
    """Absent from an answer is a real answer.

    Every instance shares the env volume, so one that replies at all reports
    every workspace that has a directory. A workspace it does not mention has
    none, which means nobody has ever written to it.
    """

    workspace = Workspace(id=uuid.uuid4(), name="Fresh", slug="fresh-one")
    admin_client.staff_db.add(workspace)
    admin_client.staff_db.commit()

    _instances_answer(monkeypatch, {})

    detail = admin_client.get(
        f"/admin/workspace/details/{workspace.id}", follow_redirects=False
    )
    assert detail.status_code == 200
    assert "never" in detail.text
    assert "nothing yet" in detail.text


def test_a_workspace_stays_unknown_when_no_instance_answered(admin_client, monkeypatch):
    """Silence from every instance is not evidence that nothing has happened."""

    workspace = Workspace(id=uuid.uuid4(), name="Offline", slug="offline-one")
    admin_client.staff_db.add(workspace)
    admin_client.staff_db.commit()

    _instances_answer(monkeypatch, {}, answered=False)

    detail = admin_client.get(
        f"/admin/workspace/details/{workspace.id}", follow_redirects=False
    )
    assert detail.status_code == 200
    assert "unknown" in detail.text


def test_suspending_a_workspace_through_the_form_actually_saves(admin_client):
    """The write path, not just the page it is reached from.

    Every other test here asks for a page and checks it came back, which a
    broken save survives untouched: the form renders, the POST fails, and the
    only sign is an error banner nobody automated. sqladmin runs
    ``on_model_change`` through ``anyio.from_thread``, so a dependency that
    moves that attribute takes out every edit in the console at once while
    leaving all ten pages returning 200.
    """
    workspace = Workspace(id=uuid.uuid4(), name="Noisy", slug="noisy-one", is_active=True)
    admin_client.staff_db.add(workspace)
    admin_client.staff_db.commit()

    saved = admin_client.post(
        f"/admin/workspace/edit/{workspace.id}",
        data={"is_active": "false"},
        follow_redirects=False,
    )
    assert saved.status_code in (302, 303), saved.text

    admin_client.staff_db.expire_all()
    assert admin_client.staff_db.get(Workspace, workspace.id).is_active is False


def _suspending_the_form(admin_client, monkeypatch):
    """Make the call the console is expected to make visible to a test."""
    closed = []
    monkeypatch.setattr(
        panel.activity,
        "evict_workspace",
        lambda slug, reason=None, timeout=None: closed.append(slug) or 1,
    )
    return closed


def _evictions_settled(closed):
    """The console asks for the eviction in the background, so give it a moment."""
    deadline = time.monotonic() + 5
    while not closed and time.monotonic() < deadline:
        time.sleep(0.01)
    return closed


def test_suspending_a_workspace_through_the_form_closes_its_open_sockets(admin_client, monkeypatch):
    """Refusing new requests is not the whole of a suspension.

    An instance stops serving a suspended workspace at its next resolve, but a
    tab that already has it open keeps its socket and is never asked again. The
    console has to close those, and the only place it knows a workspace was
    just suspended is this save.
    """
    closed = _suspending_the_form(admin_client, monkeypatch)
    workspace = Workspace(id=uuid.uuid4(), name="Loud", slug="loud-one", is_active=True)
    admin_client.staff_db.add(workspace)
    admin_client.staff_db.commit()

    saved = admin_client.post(
        f"/admin/workspace/edit/{workspace.id}",
        data={"is_active": "false"},
        follow_redirects=False,
    )
    assert saved.status_code in (302, 303), saved.text
    assert _evictions_settled(closed) == ["loud-one"]


def test_a_suspension_save_does_not_wait_for_an_instance(admin_client, monkeypatch):
    """The save asks for the eviction and returns: a slow instance costs
    promptness, not a stalled admin POST."""
    started = threading.Event()
    release = threading.Event()

    def slow_evict(slug, reason=None, timeout=None):
        started.set()
        release.wait(10)
        return 1

    monkeypatch.setattr(panel.activity, "evict_workspace", slow_evict)
    workspace = Workspace(id=uuid.uuid4(), name="Stuck", slug="stuck-one", is_active=True)
    admin_client.staff_db.add(workspace)
    admin_client.staff_db.commit()

    try:
        began = time.monotonic()
        saved = admin_client.post(
            f"/admin/workspace/edit/{workspace.id}",
            data={"is_active": "false"},
            follow_redirects=False,
        )
        waited = time.monotonic() - began
    finally:
        release.set()

    assert saved.status_code in (302, 303), saved.text
    assert waited < 2.0, f"the save waited {waited:.1f}s for the instance"
    assert started.wait(5), "the eviction was never asked for"


def test_an_eviction_that_fails_is_written_down(admin_client, monkeypatch, caplog):
    """Nothing waits on the eviction, so a failure has no caller to raise into.

    Left alone it surfaces as the loop's own "Task exception was never
    retrieved" line, which does not say which workspace it was for. The done
    callback is the only place that still knows.
    """

    def broken_evict(slug, reason=None, timeout=None):
        raise RuntimeError("the instance refused the eviction")

    monkeypatch.setattr(panel.activity, "evict_workspace", broken_evict)
    workspace = Workspace(id=uuid.uuid4(), name="Broken", slug="broken-one", is_active=True)
    admin_client.staff_db.add(workspace)
    admin_client.staff_db.commit()

    with caplog.at_level(logging.WARNING):
        saved = admin_client.post(
            f"/admin/workspace/edit/{workspace.id}",
            data={"is_active": "false"},
            follow_redirects=False,
        )
        assert saved.status_code in (302, 303), saved.text
        deadline = time.monotonic() + 5
        while not caplog.records and time.monotonic() < deadline:
            time.sleep(0.01)

    lines = [record.getMessage() for record in caplog.records]
    assert any("broken-one" in line for line in lines), lines


def test_a_save_that_leaves_a_workspace_active_closes_nothing(admin_client, monkeypatch):
    closed = _suspending_the_form(admin_client, monkeypatch)
    workspace = Workspace(id=uuid.uuid4(), name="Quiet", slug="quiet-one", is_active=True)
    admin_client.staff_db.add(workspace)
    admin_client.staff_db.commit()

    saved = admin_client.post(
        f"/admin/workspace/edit/{workspace.id}",
        data={"is_active": "true"},
        follow_redirects=False,
    )
    assert saved.status_code in (302, 303), saved.text
    assert closed == []


def _account(db, email="locked-out@example.com", password="their-own-password"):
    from app.models import User
    from app.security import get_password_hash

    user = User(
        id=uuid.uuid4(),
        email=email,
        username=email.split("@")[0],
        password_hash=get_password_hash(password),
        tier="free",
    )
    db.add(user)
    db.commit()
    return user


def _user_form(user, **extra):
    form = {"id": str(user.id), "is_active": "true", "tier": user.tier or "free"}
    form.update(extra)
    return form


def test_a_superadmin_can_set_a_password_for_a_locked_out_account(admin_client):
    from app.models import User
    from app.security import verify_password

    db = admin_client.staff_db
    user = _account(db)
    before = user.token_version or 0

    saved = admin_client.post(
        f"/admin/user/edit/{user.id}",
        data=_user_form(user, password_hash="a-long-enough-password"),
        follow_redirects=False,
    )
    assert saved.status_code in (302, 303), saved.text

    db.expire_all()
    changed = db.get(User, user.id)
    assert verify_password("a-long-enough-password", changed.password_hash)
    assert changed.token_version == before + 1


def test_an_ordinary_save_leaves_the_password_alone(admin_client):
    """The field is optional, so suspending an account must not demand one."""
    from app.models import User
    from app.security import verify_password

    db = admin_client.staff_db
    user = _account(db, email="still-mine@example.com")

    saved = admin_client.post(
        f"/admin/user/edit/{user.id}",
        data=_user_form(user, is_active="false", password_hash=""),
        follow_redirects=False,
    )
    assert saved.status_code in (302, 303), saved.text

    db.expire_all()
    kept = db.get(User, user.id)
    assert kept.is_active is False
    assert verify_password("their-own-password", kept.password_hash)
    assert (kept.token_version or 0) == 0


def test_the_form_never_carries_the_current_hash(admin_client):
    db = admin_client.staff_db
    user = _account(db, email="no-leak@example.com")

    page = admin_client.get(f"/admin/user/edit/{user.id}").text
    assert user.password_hash not in page
    assert 'id="password_hash"' in page


def test_support_cannot_set_a_password(admin_client):
    from app.models import User
    from app.security import verify_password

    db = admin_client.staff_db
    user = _account(db, email="not-yours@example.com")
    db.add(
        AdminUser(
            id=uuid.uuid4(),
            email="support-pw@example.com",
            password_hash=get_password_hash("supportpassword"),
            role="support",
            is_active=True,
        )
    )
    db.commit()
    admin_client.post(
        "/admin/login", data={"username": "support-pw@example.com", "password": "supportpassword"}
    )

    refused = admin_client.post(
        f"/admin/user/edit/{user.id}",
        data=_user_form(user, password_hash="a-long-enough-password"),
        follow_redirects=False,
    )
    assert refused.status_code not in (302, 303)

    db.expire_all()
    assert verify_password("their-own-password", db.get(User, user.id).password_hash)


def _staff_form(email, role="support", password="a-long-enough-password"):
    return {"email": email, "role": role, "password_hash": password}


def test_a_superadmin_can_add_a_staff_account(admin_client):
    """The reason this exists: adding a colleague without a shell on the box."""
    from app.models import AdminUser

    made = admin_client.post(
        "/admin/admin-user/create",
        data=_staff_form("new-colleague@example.com"),
        follow_redirects=False,
    )
    assert made.status_code in (302, 303), made.text

    admin_client.staff_db.expire_all()
    added = (
        admin_client.staff_db.query(AdminUser)
        .filter(AdminUser.email == "new-colleague@example.com")
        .first()
    )
    assert added is not None
    assert added.role == "support"


def test_the_password_is_stored_hashed_and_works(admin_client):
    """A stored plaintext password would be readable by anyone with the panel."""
    from app.models import AdminUser
    from app.security import verify_password

    admin_client.post(
        "/admin/admin-user/create",
        data=_staff_form("hashed@example.com", password="correct-horse-battery"),
        follow_redirects=False,
    )

    admin_client.staff_db.expire_all()
    added = (
        admin_client.staff_db.query(AdminUser)
        .filter(AdminUser.email == "hashed@example.com")
        .first()
    )
    assert added is not None
    assert added.password_hash != "correct-horse-battery"
    assert verify_password("correct-horse-battery", added.password_hash)


def test_a_short_password_is_refused(admin_client):
    """Twelve characters, the same floor the bootstrap script enforces."""
    from app.models import AdminUser

    refused = admin_client.post(
        "/admin/admin-user/create",
        data=_staff_form("tooshort@example.com", password="short"),
        follow_redirects=False,
    )
    assert refused.status_code not in (302, 303)

    admin_client.staff_db.expire_all()
    assert (
        admin_client.staff_db.query(AdminUser)
        .filter(AdminUser.email == "tooshort@example.com")
        .first()
        is None
    )


def test_an_unknown_role_is_refused(admin_client):
    """The role decides what the account can read, so it is not free text."""
    from app.models import AdminUser

    refused = admin_client.post(
        "/admin/admin-user/create",
        data=_staff_form("badrole@example.com", role="root"),
        follow_redirects=False,
    )
    assert refused.status_code not in (302, 303)

    admin_client.staff_db.expire_all()
    assert (
        admin_client.staff_db.query(AdminUser)
        .filter(AdminUser.email == "badrole@example.com")
        .first()
        is None
    )


def test_the_audit_trail_does_not_keep_the_password(admin_client):
    """Recording who added an account is useful. Recording the password they
    chose is a second place to steal it from, and it outlives the account."""
    from app.models import AdminAction

    admin_client.post(
        "/admin/admin-user/create",
        data=_staff_form("audited@example.com", password="a-memorable-secret"),
        follow_redirects=False,
    )

    admin_client.staff_db.expire_all()
    rows = admin_client.staff_db.query(AdminAction).all()
    assert rows, "the creation should have been recorded at all"
    for row in rows:
        assert "a-memorable-secret" not in str(row.changes)


def test_a_staff_account_can_be_stopped(admin_client):
    """Removing someone's access should not need a shell on the box either."""
    from app.models import AdminUser

    admin_client.post(
        "/admin/admin-user/create",
        data=_staff_form("leaver@example.com"),
        follow_redirects=False,
    )
    admin_client.staff_db.expire_all()
    leaver = (
        admin_client.staff_db.query(AdminUser)
        .filter(AdminUser.email == "leaver@example.com")
        .first()
    )
    assert leaver is not None and leaver.is_active

    stopped = admin_client.post(
        f"/admin/admin-user/edit/{leaver.id}", data={}, follow_redirects=False
    )
    assert stopped.status_code in (302, 303), stopped.text

    admin_client.staff_db.expire_all()
    assert admin_client.staff_db.get(AdminUser, leaver.id).is_active is False


def test_the_last_superadmin_cannot_be_stopped(admin_client):
    """A console that can lock everyone out of itself is recovered with a shell
    on the box, which is the thing this view exists to avoid."""
    from app.models import AdminUser

    only = (
        admin_client.staff_db.query(AdminUser)
        .filter(AdminUser.role == "superadmin", AdminUser.is_active.is_(True))
        .all()
    )
    assert len(only) == 1, "the fixture should sign in the only superadmin"

    refused = admin_client.post(
        f"/admin/admin-user/edit/{only[0].id}", data={}, follow_redirects=False
    )
    assert refused.status_code not in (302, 303)

    admin_client.staff_db.expire_all()
    assert admin_client.staff_db.get(AdminUser, only[0].id).is_active is True


def test_editing_a_staff_account_cannot_change_the_role(admin_client):
    """Changing what a colleague may see is a different decision from taking
    their access away, and the edit form is only for the second."""
    from app.models import AdminUser

    admin_client.post(
        "/admin/admin-user/create",
        data=_staff_form("support-only@example.com", role="support"),
        follow_redirects=False,
    )
    admin_client.staff_db.expire_all()
    account = (
        admin_client.staff_db.query(AdminUser)
        .filter(AdminUser.email == "support-only@example.com")
        .first()
    )
    assert account is not None

    admin_client.post(
        f"/admin/admin-user/edit/{account.id}",
        data={"is_active": "y", "role": "superadmin"},
        follow_redirects=False,
    )

    admin_client.staff_db.expire_all()
    assert admin_client.staff_db.get(AdminUser, account.id).role == "support"


def _key(db, owner, name, *, age_days=5, used_days_ago=None):
    import datetime

    from app.models import APIKey

    now = datetime.datetime.now(datetime.timezone.utc)
    key = APIKey(
        id=uuid.uuid4(),
        name=name,
        prefix="visdom_live",
        hashed_key=uuid.uuid4().hex,
        user_id=owner.id,
        created_at=now - datetime.timedelta(days=age_days),
        last_used_at=(
            None if used_days_ago is None else now - datetime.timedelta(days=used_days_ago)
        ),
    )
    db.add(key)
    return key


def _owner(db):
    from app.models import User

    user = User(
        id=uuid.uuid4(),
        email=f"owner-{uuid.uuid4().hex[:6]}@example.com",
        username=f"owner-{uuid.uuid4().hex[:6]}",
        password_hash="x",
    )
    db.add(user)
    return user


def test_the_cleanup_page_links_to_the_unused_keys_page(admin_client):
    db = admin_client.staff_db
    _key(db, _owner(db), "forgotten")
    db.commit()

    cleanup = admin_client.get("/admin/janitor").text
    assert 'href="?section=keys"' in cleanup
    assert "Revoke forgotten" not in cleanup

    keys = admin_client.get("/admin/janitor?section=keys").text
    assert "forgotten" in keys
    assert 'name="revoke_one"' in keys


def test_revoking_one_unused_key_switches_it_off_and_records_it(admin_client):
    from app.models import AdminAction, APIKey

    db = admin_client.staff_db
    owner = _owner(db)
    forgotten = _key(db, owner, "forgotten")
    other = _key(db, owner, "also-forgotten")
    db.commit()

    done = admin_client.post(
        "/admin/janitor",
        data={"intent": "revoke", "key_id": str(forgotten.id)},
        follow_redirects=False,
    )
    assert done.status_code == 303
    assert "Revoked+1+unused+key" in done.headers["location"]

    db.expire_all()
    assert db.get(APIKey, forgotten.id).is_active is False
    assert db.get(APIKey, other.id).is_active is True
    entry = db.query(AdminAction).filter(AdminAction.row_id == str(forgotten.id)).one()
    assert entry.model == "APIKey"
    assert entry.changes["is_active"] is False


def test_revoke_all_switches_off_every_unused_key_and_nothing_else(admin_client):
    from app.models import APIKey

    db = admin_client.staff_db
    owner = _owner(db)
    stale = [_key(db, owner, f"stale-{n}") for n in range(3)]
    in_use = _key(db, owner, "in-use", used_days_ago=1)
    brand_new = _key(db, owner, "brand-new", age_days=0)
    db.commit()

    admin_client.post("/admin/janitor", data={"intent": "revoke_all"}, follow_redirects=False)

    db.expire_all()
    assert all(db.get(APIKey, key.id).is_active is False for key in stale)
    assert db.get(APIKey, in_use.id).is_active is True
    assert db.get(APIKey, brand_new.id).is_active is True


def test_a_key_that_is_in_use_cannot_be_revoked_from_the_cleanup_page(admin_client):
    """The route is reachable without the page, so the page's list is not
    trusted: a key that is not on it is left alone."""
    from app.models import APIKey

    db = admin_client.staff_db
    in_use = _key(db, _owner(db), "in-use", used_days_ago=1)
    db.commit()

    done = admin_client.post(
        "/admin/janitor",
        data={"intent": "revoke", "key_id": str(in_use.id)},
        follow_redirects=False,
    )
    assert "Nothing+was+revoked" in done.headers["location"]
    db.expire_all()
    assert db.get(APIKey, in_use.id).is_active is True


def test_a_key_name_cannot_reach_the_pages_javascript(admin_client):
    """Key names are typed by users; they reach the confirmation only as text."""
    db = admin_client.staff_db
    _key(db, _owner(db), '"><script>alert(1)</script>')
    db.commit()

    page = admin_client.get("/admin/janitor?section=keys").text
    assert "Revoke &#34;&gt;&lt;script&gt;alert(1)&lt;/script&gt;?" in page
    assert "<script>alert(1)" not in page


def _flashes(page):
    import json
    import re

    found = re.search(r'<script type="application/json" id="ap-flash">(.*?)</script>', page, re.S)
    assert found, "the page carries no notifications block"
    return json.loads(found.group(1))


def test_an_action_reports_back_as_a_notification_of_its_kind(admin_client):
    done = admin_client.post("/admin/janitor?section=keys", data={"intent": "revoke"}, follow_redirects=False)
    assert "notice_kind=error" in done.headers["location"]

    page = admin_client.get(done.headers["location"]).text
    assert _flashes(page) == [{"kind": "error", "message": "Select at least one key first."}]


def test_a_notice_cannot_break_out_of_the_notifications_block(admin_client):
    sneaky = "</script><script>alert(1)</script>"
    page = admin_client.get("/admin/janitor", params={"notice": sneaky, "notice_kind": "success"}).text
    assert "<script>alert(1)" not in page
    assert _flashes(page) == [{"kind": "success", "message": sneaky}]


def test_a_page_with_nothing_to_report_shows_no_notification(admin_client):
    assert _flashes(admin_client.get("/admin/janitor").text) == []


def test_no_admin_page_falls_back_to_the_browsers_own_dialogs():
    import pathlib
    import re

    templates = pathlib.Path(panel.__file__).parent / "templates"
    for template in templates.rglob("*.html"):
        text = template.read_text()
        assert not re.search(r"(?<![\w.])confirm\(", text), template.name
        assert not re.search(r"\son(?:click|submit|change)=", text), template.name


def test_deleting_a_row_asks_in_the_consoles_own_dialog(admin_client):
    page = admin_client.get("/admin/membership/list").text
    assert 'class="modal-content ap-confirm"' in page
    assert 'id="modal-delete-button"' in page


def _workspace(db, slug):
    workspace = Workspace(id=uuid.uuid4(), name=slug, slug=slug)
    db.add(workspace)
    return workspace


def _shared_link(db, workspace, *, expired_days_ago, email=None):
    import datetime

    from app.models import SharedLink

    now = datetime.datetime.now(datetime.timezone.utc)
    link = SharedLink(
        id=uuid.uuid4(),
        workspace_id=workspace.id,
        role="member",
        invite_email=email,
        expires_at=now - datetime.timedelta(days=expired_days_ago),
    )
    db.add(link)
    return link


def _invite(db, workspace, email):
    from app.models import WorkspaceInvite

    invite = WorkspaceInvite(id=uuid.uuid4(), workspace_id=workspace.id, email=email, role="member")
    db.add(invite)
    return invite


def test_each_leftover_list_links_to_a_page_of_its_own(admin_client):
    db = admin_client.staff_db
    workspace = _workspace(db, "left-behind")
    _shared_link(db, workspace, expired_days_ago=3, email="gone@example.com")
    _invite(db, workspace, _owner(db).email)
    db.commit()

    cleanup = admin_client.get("/admin/janitor").text
    assert 'href="?section=links"' in cleanup
    assert 'href="?section=invites"' in cleanup

    links = admin_client.get("/admin/janitor?section=links").text
    assert "gone@example.com" in links
    assert 'name="delete_one"' in links
    invites = admin_client.get("/admin/janitor?section=invites").text
    assert "left-behind" in invites
    assert 'name="delete_one"' in invites


def test_a_list_with_nothing_on_it_still_links_to_its_page(admin_client):
    """The way in cannot depend on there being something to clean up: staff open
    the page to check, and an empty card with no link reads as a missing feature."""
    cleanup = admin_client.get("/admin/janitor").text
    assert "Nothing to clean up here." in cleanup
    for section in ("keys", "links", "invites"):
        assert f'href="?section={section}"' in cleanup

    empty = admin_client.get("/admin/janitor?section=links")
    assert empty.status_code == 200
    assert "No links to clean up." in empty.text


def test_deleting_one_expired_link_leaves_the_rest_and_records_it(admin_client):
    from app.models import AdminAction, SharedLink

    db = admin_client.staff_db
    workspace = _workspace(db, "two-links")
    doomed = _shared_link(db, workspace, expired_days_ago=3, email="a@example.com")
    kept = _shared_link(db, workspace, expired_days_ago=5, email="b@example.com")
    db.commit()
    doomed_id, kept_id = doomed.id, kept.id

    done = admin_client.post(
        "/admin/janitor?section=links", data={"delete_one": str(doomed_id)}, follow_redirects=False
    )
    assert "Deleted+1+link" in done.headers["location"]
    assert "section=links" in done.headers["location"]

    db.expire_all()
    assert db.get(SharedLink, doomed_id) is None
    assert db.get(SharedLink, kept_id) is not None
    entry = db.query(AdminAction).filter(AdminAction.row_id == str(doomed_id)).one()
    assert (entry.action, entry.model) == ("delete", "SharedLink")
    assert entry.changes["issued_to"] == "a@example.com"


def test_a_link_still_in_date_cannot_be_deleted_from_the_cleanup_page(admin_client):
    from app.models import SharedLink

    db = admin_client.staff_db
    live = _shared_link(db, _workspace(db, "live-link"), expired_days_ago=-3)
    db.commit()

    done = admin_client.post(
        "/admin/janitor?section=links", data={"delete_one": str(live.id)}, follow_redirects=False
    )
    assert "notice_kind=info" in done.headers["location"]
    db.expire_all()
    assert db.get(SharedLink, live.id) is not None


def test_delete_all_removes_only_invites_to_people_who_signed_up(admin_client):
    from app.models import WorkspaceInvite

    db = admin_client.staff_db
    workspace = _workspace(db, "invites-here")
    answered = [_invite(db, workspace, _owner(db).email) for _ in range(2)]
    pending = _invite(db, workspace, "not-yet@example.com")
    db.commit()
    answered_ids, pending_id = [invite.id for invite in answered], pending.id

    done = admin_client.post(
        "/admin/janitor?section=invites", data={"intent": "delete_all"}, follow_redirects=False
    )
    assert "Deleted+2+invites" in done.headers["location"]
    db.expire_all()
    assert all(db.get(WorkspaceInvite, invite_id) is None for invite_id in answered_ids)
    assert db.get(WorkspaceInvite, pending_id) is not None


def test_deleting_with_nothing_selected_deletes_nothing(admin_client):
    from app.models import WorkspaceInvite

    db = admin_client.staff_db
    invite = _invite(db, _workspace(db, "unselected"), _owner(db).email)
    db.commit()

    done = admin_client.post(
        "/admin/janitor?section=invites", data={"intent": "delete"}, follow_redirects=False
    )
    assert "Select+at+least+one+invite" in done.headers["location"]
    db.expire_all()
    assert db.get(WorkspaceInvite, invite.id) is not None


def test_support_sees_the_leftovers_but_cannot_delete_them(admin_client):
    from app.models import SharedLink

    db = admin_client.staff_db
    link = _shared_link(db, _workspace(db, "support-view"), expired_days_ago=3)
    db.add(
        AdminUser(
            id=uuid.uuid4(),
            email="support@example.com",
            password_hash=get_password_hash("supportpassword"),
            role="support",
            is_active=True,
        )
    )
    db.commit()
    admin_client.post("/admin/login", data={"username": "support@example.com", "password": "supportpassword"})

    page = admin_client.get("/admin/janitor?section=links").text
    assert "but not delete them" in page

    done = admin_client.post(
        "/admin/janitor?section=links", data={"delete_one": str(link.id)}, follow_redirects=False
    )
    assert "notice_kind=error" in done.headers["location"]
    db.expire_all()
    assert db.get(SharedLink, link.id) is not None


def test_moving_a_whole_plan_moves_every_account_on_it(admin_client):
    from app.models import AdminAction, User

    db = admin_client.staff_db
    movers = [_account(db, email=f"mover{n}@example.com") for n in range(3)]
    staying = _account(db, email="already-paid@example.com")
    staying.tier = "pro"
    db.commit()

    done = admin_client.post(
        "/admin/plan-moves",
        data={"from_plan": "free", "to_plan": "pro"},
        follow_redirects=False,
    )
    assert "Moved+3+accounts" in done.headers["location"]

    db.expire_all()
    assert {db.get(User, user.id).tier for user in movers} == {"pro"}
    assert db.get(User, staying.id).tier == "pro"
    entries = db.query(AdminAction).filter(AdminAction.row_id == str(movers[0].id)).all()
    assert entries and entries[0].changes["moved_from"] == "free"


def test_moving_to_the_same_plan_changes_nothing(admin_client):
    db = admin_client.staff_db
    _account(db, email="staying-put@example.com")

    done = admin_client.post(
        "/admin/plan-moves",
        data={"from_plan": "free", "to_plan": "free"},
        follow_redirects=False,
    )
    assert "notice_kind=info" in done.headers["location"]


def _pick(admin_client, to_plan, accounts, query=""):
    form = {"intent": "move_picked", "to_plan": to_plan, "row_ids": [str(a.id) for a in accounts]}
    return admin_client.post(f"/admin/plan-moves{query}", data=form, follow_redirects=False)


def test_ticked_accounts_move_together_whatever_plan_they_were_on(admin_client):
    from app.models import AdminAction, User

    db = admin_client.staff_db
    on_free = _account(db, email="picked-free@example.com")
    on_enterprise = _account(db, email="picked-enterprise@example.com")
    on_enterprise.tier = "enterprise"
    already = _account(db, email="picked-already@example.com")
    already.tier = "pro"
    left_alone = _account(db, email="not-picked@example.com")
    db.commit()

    done = _pick(admin_client, "pro", [on_free, on_enterprise, already])
    assert "notice_kind=success" in done.headers["location"]
    assert "Moved+2+accounts+to+pro" in done.headers["location"]
    assert "1+was+already+on+it" in done.headers["location"]

    db.expire_all()
    assert {db.get(User, a.id).tier for a in (on_free, on_enterprise, already)} == {"pro"}
    assert db.get(User, left_alone.id).tier == "free"
    moved_from = {
        entry.row_id: entry.changes["moved_from"]
        for entry in db.query(AdminAction).filter(AdminAction.model == "User")
    }
    assert moved_from == {str(on_free.id): "free", str(on_enterprise.id): "enterprise"}


def test_the_account_list_can_be_searched_and_filtered_by_plan(admin_client):
    db = admin_client.staff_db
    _account(db, email="alpha.search@example.com")
    paid = _account(db, email="beta.search@example.com")
    paid.tier = "pro"
    db.commit()

    everyone = admin_client.get("/admin/plan-moves").text
    assert "alpha.search@example.com" in everyone and "beta.search@example.com" in everyone

    by_name = admin_client.get("/admin/plan-moves?q=ALPHA.search").text
    assert "alpha.search@example.com" in by_name
    assert "beta.search@example.com" not in by_name

    by_plan = admin_client.get("/admin/plan-moves?plan=pro").text
    assert "beta.search@example.com" in by_plan
    assert "alpha.search@example.com" not in by_plan

    nobody = admin_client.get("/admin/plan-moves?q=no-such-account").text
    assert "No account matches that." in nobody


def test_a_search_treats_percent_and_underscore_as_plain_text(admin_client):
    db = admin_client.staff_db
    _account(db, email="plain@example.com")

    assert "plain@example.com" not in admin_client.get("/admin/plan-moves?q=%25").text
    assert "plain@example.com" not in admin_client.get("/admin/plan-moves?q=pl_in").text


def test_moving_with_nothing_ticked_changes_nothing(admin_client):
    from app.models import AdminAction, User

    db = admin_client.staff_db
    user = _account(db, email="unticked@example.com")

    done = _pick(admin_client, "pro", [])
    assert "notice_kind=info" in done.headers["location"]

    db.expire_all()
    assert db.get(User, user.id).tier == "free"
    assert db.query(AdminAction).count() == 0


def test_ticked_accounts_cannot_go_onto_an_archived_plan(admin_client):
    from app.models import Plan, User

    db = admin_client.staff_db
    user = _account(db, email="not-onto-retired@example.com")
    db.add(
        Plan(
            id="retired",
            name="Retired",
            price=0,
            sort_order=9,
            is_public=False,
            archived_at=utcnow(),
            limits={"workspaces": 1, "members": 1, "api_keys": 1, "storage_mb": 1, "workspace_storage_mb": 1},
            features=[],
        )
    )
    db.commit()

    done = _pick(admin_client, "retired", [user])
    assert "notice_kind=error" in done.headers["location"]
    db.expire_all()
    assert db.get(User, user.id).tier == "free"


def test_the_search_is_kept_after_a_move(admin_client):
    db = admin_client.staff_db
    user = _account(db, email="kept.filter@example.com")

    done = _pick(admin_client, "pro", [user], query="?q=kept.filter&plan=free")
    assert "q=kept.filter" in done.headers["location"]
    assert "plan=free" in done.headers["location"]


def test_support_cannot_move_ticked_accounts(admin_client):
    from app.models import User

    db = admin_client.staff_db
    user = _account(db, email="support-cannot-pick@example.com")
    db.add(
        AdminUser(
            id=uuid.uuid4(),
            email="support-picks@example.com",
            password_hash=get_password_hash("supportpassword"),
            role="support",
            is_active=True,
        )
    )
    db.commit()
    admin_client.post(
        "/admin/login",
        data={"username": "support-picks@example.com", "password": "supportpassword"},
    )

    assert _pick(admin_client, "pro", [user]).status_code == 403
    db.expire_all()
    assert db.get(User, user.id).tier == "free"


def test_nobody_can_be_moved_onto_an_archived_plan(admin_client):
    from app.models import Plan, User

    db = admin_client.staff_db
    user = _account(db, email="not-archived@example.com")
    db.add(
        Plan(
            id="retired",
            name="Retired",
            price=0,
            sort_order=9,
            is_public=False,
            archived_at=utcnow(),
            limits={"workspaces": 1, "members": 1, "api_keys": 1, "storage_mb": 1, "workspace_storage_mb": 1},
            features=[],
        )
    )
    db.commit()

    done = admin_client.post(
        "/admin/plan-moves",
        data={"from_plan": "free", "to_plan": "retired"},
        follow_redirects=False,
    )
    assert "notice_kind=error" in done.headers["location"]
    db.expire_all()
    assert db.get(User, user.id).tier == "free"


def test_support_cannot_reach_the_plan_moves_page(admin_client):
    from app.models import User

    db = admin_client.staff_db
    user = _account(db, email="support-cannot@example.com")
    db.add(
        AdminUser(
            id=uuid.uuid4(),
            email="support-moves@example.com",
            password_hash=get_password_hash("supportpassword"),
            role="support",
            is_active=True,
        )
    )
    db.commit()
    admin_client.post(
        "/admin/login",
        data={"username": "support-moves@example.com", "password": "supportpassword"},
    )

    assert admin_client.get("/admin/plan-moves").status_code == 403
    refused = admin_client.post(
        "/admin/plan-moves",
        data={"from_plan": "free", "to_plan": "pro"},
        follow_redirects=False,
    )
    assert refused.status_code == 403
    db.expire_all()
    assert db.get(User, user.id).tier == "free"


TEAM_LIMITS = {
    "workspaces": 3,
    "members": 5,
    "api_keys": 4,
    "storage_mb": 2048,
    "workspace_storage_mb": 1024,
    "workspace_memory_mb": 512,
}


def _limit_boxes(limits):
    """The plan form's limit inputs, an empty box standing for unlimited."""
    return {f"limits-{key}": "" if value is None else str(value) for key, value in limits.items()}


def _plan_form(plan_id="team", limits=None, **extra):
    form = {
        "id": plan_id,
        "name": "Team",
        "price": "12",
        "sort_order": "5",
        "is_public": "y",
        "features": "3 workspaces",
        "retention_days": "30",
    }
    form.update(_limit_boxes(TEAM_LIMITS if limits is None else limits))
    form.update(extra)
    return form


def test_a_superadmin_can_add_a_plan(admin_client):
    from app.models import Plan

    made = admin_client.post("/admin/plan/create", data=_plan_form(), follow_redirects=False)
    assert made.status_code in (302, 303), made.text

    admin_client.staff_db.expire_all()
    plan = admin_client.staff_db.get(Plan, "team")
    assert plan.limits == TEAM_LIMITS
    assert plan.features == ["3 workspaces"]


def test_features_are_typed_one_to_a_line(admin_client):
    from app.models import Plan

    typed = "5 workspaces\n\n  Priority support  \r\nShared links\n"
    made = admin_client.post(
        "/admin/plan/create", data=_plan_form("lined", features=typed), follow_redirects=False
    )
    assert made.status_code in (302, 303), made.text

    admin_client.staff_db.expire_all()
    assert admin_client.staff_db.get(Plan, "lined").features == [
        "5 workspaces",
        "Priority support",
        "Shared links",
    ]
    page = admin_client.get("/admin/plan/edit/lined").text
    assert "5 workspaces\nPriority support\nShared links" in page.replace("\r\n", "\n")
    assert "[&#34;" not in page and '["5' not in page


def test_an_empty_limit_box_means_unlimited(admin_client):
    from app.models import Plan

    limits = dict(TEAM_LIMITS, members=None, storage_mb=None)
    made = admin_client.post(
        "/admin/plan/create", data=_plan_form("roomy", limits=limits), follow_redirects=False
    )
    assert made.status_code in (302, 303), made.text

    admin_client.staff_db.expire_all()
    assert admin_client.staff_db.get(Plan, "roomy").limits == limits


@pytest.mark.parametrize("typed", ["three", "-1", "1.5", "1e3"])
def test_a_limit_that_is_not_a_whole_number_is_refused(admin_client, typed):
    from app.models import Plan

    form = _plan_form("typo")
    form["limits-workspaces"] = typed
    refused = admin_client.post("/admin/plan/create", data=form, follow_redirects=False)

    assert refused.status_code not in (302, 303)
    assert "Workspaces must be a whole number" in refused.text
    assert 'class="ap-limits is-invalid"' in refused.text
    assert f'value="{typed}"' in refused.text
    admin_client.staff_db.expire_all()
    assert admin_client.staff_db.get(Plan, "typo") is None


def test_the_plan_form_shows_a_box_for_each_limit(admin_client):
    from app import billing

    page = admin_client.get("/admin/plan/edit/free").text

    for key in billing.LIMIT_KEYS:
        assert f'name="limits-{key}"' in page
    assert 'name="limits-workspaces" value="1"' in page
    assert 'name="limits"' not in page

    unlimited = admin_client.get("/admin/plan/edit/enterprise").text
    assert 'name="limits-workspaces" value=""' in unlimited


def test_an_empty_memory_box_says_it_is_the_server_default(admin_client):
    page = admin_client.get("/admin/plan/edit/free").text

    assert 'name="limits-workspace_memory_mb" value="512"' in page
    assert 'placeholder="Server default"' in page


def test_a_plan_with_a_missing_limit_is_refused(admin_client):
    from app.models import Plan

    refused = admin_client.post(
        "/admin/plan/create",
        data=_plan_form("gappy", limits={"workspaces": 3, "members": 5}),
        follow_redirects=False,
    )
    assert refused.status_code not in (302, 303)
    admin_client.staff_db.expire_all()
    assert admin_client.staff_db.get(Plan, "gappy") is None


def test_a_plan_id_must_be_a_slug(admin_client):
    from app.models import Plan

    refused = admin_client.post(
        "/admin/plan/create", data=_plan_form("Not A Slug!"), follow_redirects=False
    )
    assert refused.status_code not in (302, 303)
    admin_client.staff_db.expire_all()
    assert admin_client.staff_db.query(Plan).filter(Plan.name == "Team").count() == 0


def test_editing_a_plan_changes_its_limits_but_never_its_id(admin_client):
    from app.models import Plan

    admin_client.post(
        "/admin/plan/edit/pro",
        data={
            "id": "renamed",
            "name": "Pro",
            "price": "29",
            "sort_order": "1",
            "is_public": "y",
            "features": "",
            "retention_days": "90",
            **_limit_boxes(
                {
                    "workspaces": 15,
                    "members": None,
                    "api_keys": 20,
                    "storage_mb": 10240,
                    "workspace_storage_mb": 5120,
                    "workspace_memory_mb": 1024,
                }
            ),
        },
        follow_redirects=False,
    )
    admin_client.staff_db.expire_all()
    assert admin_client.staff_db.get(Plan, "renamed") is None
    changed = admin_client.staff_db.get(Plan, "pro").limits
    assert changed["workspaces"] == 15
    assert changed["members"] is None


def test_the_plan_dropdown_marks_hidden_and_archived_plans(admin_client):
    import datetime

    from app.models import Plan, User

    db = admin_client.staff_db
    db.add(Plan(id="internal", name="Internal", is_public=False, limits={}, features=[]))
    db.add(
        Plan(
            id="legacy",
            name="Legacy",
            archived_at=datetime.datetime.now(datetime.timezone.utc),
            limits={},
            features=[],
        )
    )
    user = User(id=uuid.uuid4(), email="picker@example.com", username="picker", password_hash="x")
    db.add(user)
    db.commit()

    page = admin_client.get(f"/admin/user/edit/{user.id}").text
    assert "Internal (hidden)" in page
    assert "Legacy (archived)" in page


def test_an_account_cannot_be_moved_onto_an_archived_plan(admin_client):
    import datetime

    from app.models import Plan, User

    db = admin_client.staff_db
    db.add(
        Plan(
            id="legacy",
            name="Legacy",
            archived_at=datetime.datetime.now(datetime.timezone.utc),
            limits={},
            features=[],
        )
    )
    user = User(id=uuid.uuid4(), email="mover@example.com", username="mover", password_hash="x", tier="free")
    db.add(user)
    db.commit()

    admin_client.post(
        f"/admin/user/edit/{user.id}", data={"is_active": "y", "tier": "legacy"}, follow_redirects=False
    )
    db.expire_all()
    assert db.get(User, user.id).tier == "free"


def test_an_account_already_on_an_archived_plan_can_still_be_suspended(admin_client):
    """Saving for an unrelated reason must not be refused for a plan nobody is
    changing."""
    import datetime

    from app.models import Plan, User

    db = admin_client.staff_db
    db.add(
        Plan(
            id="legacy",
            name="Legacy",
            archived_at=datetime.datetime.now(datetime.timezone.utc),
            limits={},
            features=[],
        )
    )
    user = User(
        id=uuid.uuid4(), email="stayer@example.com", username="stayer", password_hash="x", tier="legacy"
    )
    db.add(user)
    db.commit()

    admin_client.post(f"/admin/user/edit/{user.id}", data={"tier": "legacy"}, follow_redirects=False)
    db.expire_all()
    record = db.get(User, user.id)
    assert record.is_active is False
    assert record.tier == "legacy"


def test_the_usage_page_renders_for_staff(admin_client):
    page = admin_client.get("/admin/usage")
    assert page.status_code == 200
    assert "Server" in page.text
    assert "This month, all workspaces" in page.text


def test_the_usage_page_lists_what_each_workspace_used(admin_client):
    import datetime

    from app.models import User, WorkspaceUsageHour
    from app.routers.usage import month_start

    db = admin_client.staff_db
    owner = User(id=uuid.uuid4(), email="busy@example.com", username="busy", password_hash="x", tier="pro")
    busy = Workspace(id=uuid.uuid4(), name="Busy", slug="busy-one", created_by=owner.id)
    quiet = Workspace(id=uuid.uuid4(), name="Quiet", slug="quiet-one", created_by=owner.id)
    db.add_all([owner, busy, quiet])
    db.commit()
    db.add(
        WorkspaceUsageHour(
            workspace_id=busy.id,
            hour_start=month_start() + datetime.timedelta(days=1, hours=9),
            active_minutes=95,
            writes=1200,
            broadcasts=3400,
            broadcast_bytes=5 * 1024 * 1024,
            peak_bytes=40 * 1024 * 1024,
            current_bytes=40 * 1024 * 1024,
        )
    )
    db.commit()

    page = admin_client.get("/admin/usage").text
    assert "busy-one" in page and "quiet-one" in page
    assert "1h 35m" in page
    assert "1,200" in page
    assert "40.0 MB" in page
    assert page.index("busy-one") < page.index("quiet-one")


def test_support_can_see_usage_and_a_stranger_cannot(admin_client):
    from app.admin.usage_view import UsageView

    class Req:
        def __init__(self, role):
            self.session = {"admin_role": role}

    assert UsageView._allowed(Req("support"))
    assert not UsageView._allowed(Req("stranger"))


def test_the_server_report_survives_a_machine_that_reports_nothing(monkeypatch, db_session):
    """On a development machine there is no /proc; the page must still render."""
    from app.admin import server_stats, usage_view

    monkeypatch.setattr(
        server_stats,
        "snapshot",
        lambda: {"cpus": 2, "load": None, "memory": None, "disk": None, "uptime_seconds": None},
    )
    report = usage_view.server_report(db_session)
    assert report["memory"] is None
    assert report["disk"] is None
    assert report["load_share"] is None


def test_a_full_disk_is_reported_as_a_share():
    from app.admin.usage_view import _share, format_bytes, format_minutes

    assert _share(69, 100) == 69
    assert _share(1, 0) is None
    assert format_bytes(40 * 1024 * 1024) == "40.0 MB"
    assert format_minutes(95) == "1h 35m"


def _nav(page_html):
    import re

    return {
        text.strip(): (href, "is-active" in cls)
        for cls, href, text in re.findall(
            r'<a class="ap-nav-row([^"]*)" href="([^"]+)">.*?<span[^>]*>([^<]+)</span>',
            page_html,
            re.S,
        )
    }


def test_each_custom_page_has_its_own_sidebar_link(admin_client):
    """Two custom views with the same exposed method name share a route name,
    so one link opens the other page. It happened with Usage and Cleanup."""
    nav = _nav(admin_client.get("/admin/janitor").text)
    assert nav["Usage"][0].endswith("/admin/usage")
    assert nav["Cleanup"][0].endswith("/admin/janitor")


def test_only_the_page_you_are_on_is_selected(admin_client):
    for path, selected in (("/admin/janitor", "Cleanup"), ("/admin/usage", "Usage")):
        nav = _nav(admin_client.get(path).text)
        active = [name for name, (_href, on) in nav.items() if on]
        assert active == [selected], (path, active)


KEYS_PAGE = "/admin/janitor?section=keys"


def _sent_to(monkeypatch, fail_for=()):
    from app.admin import panel as admin_panel

    sent = []

    def fake_send(to, subject, body):
        if to in fail_for:
            return False
        sent.append((to, subject, body))
        return True

    monkeypatch.setattr(admin_panel.outbound, "configured", lambda: True)
    monkeypatch.setattr(admin_panel.outbound, "send", fake_send)
    return sent


def test_the_keys_page_says_where_each_key_stands(admin_client):
    db = admin_client.staff_db
    owner = _owner(db)
    _key(db, owner, "never-touched")
    db.commit()

    page = admin_client.get(KEYS_PAGE).text
    assert "never-touched" in page
    assert owner.email in page
    assert "never used" in page


def test_cleanup_stays_selected_on_the_keys_page(admin_client):
    nav = _nav(admin_client.get(KEYS_PAGE).text)
    assert [name for name, (_href, on) in nav.items() if on] == ["Cleanup"]


def test_a_row_button_revokes_only_that_key(admin_client):
    from app.models import APIKey

    db = admin_client.staff_db
    owner = _owner(db)
    target, other = _key(db, owner, "target"), _key(db, owner, "other")
    db.commit()

    done = admin_client.post(
        KEYS_PAGE,
        data={"revoke_one": str(target.id), "key_ids": [str(target.id), str(other.id)]},
        follow_redirects=False,
    )
    assert "section=keys" in done.headers["location"]
    db.expire_all()
    assert db.get(APIKey, target.id).is_active is False
    assert db.get(APIKey, other.id).is_active is True


def test_revoke_with_nothing_selected_revokes_nothing(admin_client):
    """The bulk button says 'selected'; with none selected it must not fall
    through to revoking everything."""
    from app.models import APIKey

    db = admin_client.staff_db
    keys = [_key(db, _owner(db), f"keep-{n}") for n in range(2)]
    db.commit()

    done = admin_client.post(KEYS_PAGE, data={"intent": "revoke"}, follow_redirects=False)
    assert "Select+at+least+one+key" in done.headers["location"]
    db.expire_all()
    assert all(db.get(APIKey, key.id).is_active for key in keys)


def test_revoking_the_selected_keys_leaves_the_rest(admin_client):
    from app.models import APIKey

    db = admin_client.staff_db
    owner = _owner(db)
    a, b, c = (_key(db, owner, name) for name in ("a", "b", "c"))
    db.commit()

    admin_client.post(
        KEYS_PAGE, data={"intent": "revoke", "key_ids": [str(a.id), str(b.id)]}, follow_redirects=False
    )
    db.expire_all()
    assert [db.get(APIKey, k.id).is_active for k in (a, b, c)] == [False, False, True]


def test_notifying_is_refused_while_email_is_not_set_up(admin_client, monkeypatch):
    from app.admin import panel as admin_panel
    from app.models import APIKey

    monkeypatch.setattr(admin_panel.outbound, "configured", lambda: False)
    db = admin_client.staff_db
    key = _key(db, _owner(db), "quiet")
    db.commit()

    done = admin_client.post(KEYS_PAGE, data={"notify_one": str(key.id)}, follow_redirects=False)
    assert "Email+is+not+set+up" in done.headers["location"]
    db.expire_all()
    assert db.get(APIKey, key.id).owner_notified_at is None


def test_each_owner_gets_one_email_listing_all_their_keys(admin_client, monkeypatch):
    import datetime

    from app.models import APIKey

    sent = _sent_to(monkeypatch)
    db = admin_client.staff_db
    owner = _owner(db)
    first, second = _key(db, owner, "first-key"), _key(db, owner, "second-key")
    db.commit()

    admin_client.post(
        KEYS_PAGE,
        data={"intent": "notify", "key_ids": [str(first.id), str(second.id)]},
        follow_redirects=False,
    )
    assert len(sent) == 1
    to, subject, body = sent[0]
    assert to == owner.email
    assert "first-key" in body and "second-key" in body

    db.expire_all()
    marked = db.get(APIKey, first.id)
    deadline = marked.revoke_after.replace(tzinfo=marked.revoke_after.tzinfo or datetime.timezone.utc)
    days = (deadline - datetime.datetime.now(datetime.timezone.utc)).days
    assert marked.owner_notified_at is not None
    assert 29 <= days <= 30


def test_a_key_is_only_marked_once_its_owners_email_went_out(admin_client, monkeypatch):
    """Otherwise a failed send could end with a key revoked without warning."""
    from app.models import APIKey

    db = admin_client.staff_db
    reachable, unreachable = _owner(db), _owner(db)
    good, bad = _key(db, reachable, "good"), _key(db, unreachable, "bad")
    db.commit()
    _sent_to(monkeypatch, fail_for=(unreachable.email,))

    done = admin_client.post(
        KEYS_PAGE, data={"intent": "notify", "key_ids": [str(good.id), str(bad.id)]}, follow_redirects=False
    )
    assert "Could+not+email" in done.headers["location"]
    db.expire_all()
    assert db.get(APIKey, good.id).owner_notified_at is not None
    assert db.get(APIKey, bad.id).owner_notified_at is None


def test_only_keys_past_their_notice_are_revoked_as_due(admin_client):
    import datetime

    from app.models import APIKey

    now = datetime.datetime.now(datetime.timezone.utc)
    db = admin_client.staff_db
    owner = _owner(db)
    overdue, waiting = _key(db, owner, "overdue"), _key(db, owner, "waiting")
    day = datetime.timedelta(days=1)
    overdue.owner_notified_at, overdue.revoke_after = now - 31 * day, now - day
    waiting.owner_notified_at, waiting.revoke_after = now - 5 * day, now + 25 * day
    db.commit()

    assert "due for revocation" in admin_client.get(KEYS_PAGE).text
    admin_client.post(KEYS_PAGE, data={"intent": "revoke_due"}, follow_redirects=False)
    db.expire_all()
    assert db.get(APIKey, overdue.id).is_active is False
    assert db.get(APIKey, waiting.id).is_active is True


def test_keys_past_their_notice_are_switched_off_without_anyone_pressing_a_button(admin_client):
    import datetime

    from app.admin import janitor
    from app.models import AdminAction, APIKey

    now = datetime.datetime.now(datetime.timezone.utc)
    day = datetime.timedelta(days=1)
    db = admin_client.staff_db
    owner = _owner(db)
    overdue = _key(db, owner, "overdue")
    waiting = _key(db, owner, "waiting")
    used_since = _key(db, owner, "used-since", used_days_ago=2)
    never_told = _key(db, owner, "never-told")
    overdue.owner_notified_at, overdue.revoke_after = now - 31 * day, now - day
    waiting.owner_notified_at, waiting.revoke_after = now - 5 * day, now + 25 * day
    used_since.owner_notified_at, used_since.revoke_after = now - 31 * day, now - day
    db.commit()

    revoked = janitor.revoke_due_keys(db)

    assert [name for _id, name in revoked] == ["overdue"]
    db.expire_all()
    assert db.get(APIKey, overdue.id).is_active is False
    assert db.get(APIKey, waiting.id).is_active is True
    assert db.get(APIKey, used_since.id).is_active is True
    assert db.get(APIKey, never_told.id).is_active is True

    trail = db.query(AdminAction).filter(AdminAction.row_id == str(overdue.id)).one()
    assert trail.admin_email == janitor.AUTOMATIC
    assert trail.changes == {"is_active": False, "revoked_from": "notice period ended"}


def test_with_nothing_due_the_automatic_revoke_does_nothing(admin_client):
    from app.admin import janitor
    from app.models import AdminAction

    db = admin_client.staff_db
    _key(db, _owner(db), "fine")
    db.commit()

    assert janitor.revoke_due_keys(db) == []
    assert db.query(AdminAction).filter(AdminAction.model == "APIKey").count() == 0


def test_using_a_key_after_its_notice_cancels_the_notice():
    import datetime
    import types

    from app.admin import janitor

    now = datetime.datetime.now(datetime.timezone.utc)
    key = types.SimpleNamespace(
        owner_notified_at=now - datetime.timedelta(days=10),
        last_used_at=now - datetime.timedelta(days=2),
        revoke_after=now - datetime.timedelta(days=1),
    )
    assert janitor.notice_is_current(key) is False
    assert janitor.is_due(key, now) is False


def _trash_post(admin_client, intent, accounts, query=""):
    form = {"intent": intent, "row_ids": [str(a.id) for a in accounts]}
    return admin_client.post(f"/admin/account-trash{query}", data=form, follow_redirects=False)


def test_trashing_locks_an_account_out_and_deletes_nothing(admin_client):
    from app.models import AdminAction, User, Workspace

    db = admin_client.staff_db
    user = _account(db, email="to-the-trash@example.com")
    workspace = _workspace(db, "trashed-owner-lab")
    workspace.created_by = user.id
    before = user.token_version or 0
    db.commit()

    done = _trash_post(admin_client, "trash", [user])
    assert "notice_kind=success" in done.headers["location"]

    db.expire_all()
    trashed = db.get(User, user.id)
    assert trashed.trashed_at is not None
    assert trashed.trashed_by == "staff@example.com"
    assert trashed.is_active is False
    assert trashed.token_version == before + 1
    assert db.get(Workspace, workspace.id) is not None
    entry = db.query(AdminAction).filter(AdminAction.row_id == str(user.id)).one()
    assert entry.changes == {"trashed": True, "email": "to-the-trash@example.com"}

    page = admin_client.get("/admin/account-trash").text
    assert page.count("to-the-trash@example.com") >= 1
    assert "1 in the trash" in page


def test_restoring_puts_an_account_back(admin_client):
    from app.models import User

    db = admin_client.staff_db
    user = _account(db, email="back-again@example.com")
    _trash_post(admin_client, "trash", [user])

    done = _trash_post(admin_client, "restore", [user])
    assert "notice_kind=success" in done.headers["location"]

    db.expire_all()
    back = db.get(User, user.id)
    assert back.trashed_at is None and back.trashed_by is None
    assert back.is_active is True
    assert "The trash is empty." in admin_client.get("/admin/account-trash").text


def test_an_account_can_only_be_deleted_from_the_trash(admin_client):
    from app.models import User

    db = admin_client.staff_db
    user = _account(db, email="not-trashed-yet@example.com")

    done = _trash_post(admin_client, "delete", [user])
    assert "notice_kind=error" in done.headers["location"]
    db.expire_all()
    assert db.get(User, user.id) is not None


def test_deleting_from_the_trash_removes_the_account_and_is_recorded(admin_client, monkeypatch):
    from app import account_deletion
    from app.models import AdminAction, User

    monkeypatch.setattr(account_deletion, "drop_workspace", lambda workspace_id: {"bytes": 0})
    db = admin_client.staff_db
    user = _account(db, email="gone-for-good@example.com")
    user_id = user.id
    _trash_post(admin_client, "trash", [user])

    done = _trash_post(admin_client, "delete", [user])
    assert "Deleted+1+account+for+good" in done.headers["location"]

    db.expire_all()
    assert db.get(User, user_id) is None
    entry = (
        db.query(AdminAction)
        .filter(AdminAction.row_id == str(user_id), AdminAction.action == "delete")
        .one()
    )
    assert entry.admin_email == "staff@example.com"
    assert entry.changes["email"] == "gone-for-good@example.com"
    assert entry.changes["reason"] == "deleted from the trash by staff"


def test_an_account_that_owns_a_shared_workspace_is_kept(admin_client):
    from app.models import Membership, User

    db = admin_client.staff_db
    owner = _account(db, email="owner-of-shared@example.com")
    member = _account(db, email="member-of-shared@example.com")
    workspace = _workspace(db, "shared-lab")
    workspace.created_by = owner.id
    db.add(Membership(user_id=owner.id, workspace_id=workspace.id, role="admin", status="active"))
    db.add(Membership(user_id=member.id, workspace_id=workspace.id, role="member", status="active"))
    db.commit()
    _trash_post(admin_client, "trash", [owner])

    page = admin_client.get("/admin/account-trash").text
    assert "Cannot be deleted yet: it owns shared-lab" in page

    done = _trash_post(admin_client, "delete", [owner])
    assert "notice_kind=error" in done.headers["location"]
    assert "still+owns+shared-lab" in done.headers["location"]
    db.expire_all()
    assert db.get(User, owner.id) is not None


def test_a_trashed_account_cannot_be_switched_back_on_from_its_form(admin_client):
    from app.models import User

    db = admin_client.staff_db
    user = _account(db, email="form-cannot-revive@example.com")
    _trash_post(admin_client, "trash", [user])

    refused = admin_client.post(
        f"/admin/user/edit/{user.id}", data=_user_form(user), follow_redirects=False
    )
    assert refused.status_code not in (302, 303)
    db.expire_all()
    assert db.get(User, user.id).is_active is False


def test_the_trash_list_can_be_searched(admin_client):
    db = admin_client.staff_db
    _account(db, email="needle.trash@example.com")
    _account(db, email="haystack.trash@example.com")

    found = admin_client.get("/admin/account-trash?q=NEEDLE").text
    assert "needle.trash@example.com" in found
    assert "haystack.trash@example.com" not in found


@pytest.mark.parametrize("role", ["admin", "support"])
def test_only_a_superadmin_reaches_the_account_trash(admin_client, role):
    from app.models import User

    db = admin_client.staff_db
    user = _account(db, email="not-theirs-to-trash@example.com")
    db.add(
        AdminUser(
            id=uuid.uuid4(),
            email=f"{role}-trash@example.com",
            password_hash=get_password_hash("their-staff-password"),
            role=role,
            is_active=True,
        )
    )
    db.commit()
    admin_client.post(
        "/admin/login", data={"username": f"{role}-trash@example.com", "password": "their-staff-password"}
    )

    assert admin_client.get("/admin/account-trash").status_code == 403
    assert _trash_post(admin_client, "trash", [user]).status_code == 403
    assert "Account trash" not in admin_client.get("/admin/").text
    db.expire_all()
    assert db.get(User, user.id).trashed_at is None


def _staff(db, email, role):
    member = AdminUser(
        id=uuid.uuid4(),
        email=email,
        password_hash=get_password_hash("their-staff-password"),
        role=role,
        is_active=True,
    )
    db.add(member)
    db.commit()
    return member


def _sign_in(admin_client, email, password="their-staff-password"):
    admin_client.post("/admin/login", data={"username": email, "password": password})


def _grant(admin_client, group=(), single=()):
    form = {"group": list(group), "single": [f"{permission}|{member.id}" for permission, member in single]}
    return admin_client.post("/admin/permissions", data=form, follow_redirects=False)


def test_a_grant_to_every_admin_opens_the_audit_trail_to_them(admin_client):
    db = admin_client.staff_db
    _staff(db, "group-admin@example.com", "admin")

    saved = _grant(admin_client, group=["see_audit"])
    assert "Saved+1+change" in saved.headers["location"]

    _sign_in(admin_client, "group-admin@example.com")
    assert admin_client.get("/admin/admin-action/list").status_code == 200
    assert "Gave every admin permission to see the audit trail." in admin_client.get(
        "/admin/admin-action/list"
    ).text
    assert admin_client.get("/admin/account-trash").status_code == 403
    assert admin_client.get("/admin/permissions").status_code == 403


def test_a_grant_to_one_admin_does_not_reach_the_others(admin_client):
    db = admin_client.staff_db
    chosen = _staff(db, "chosen-admin@example.com", "admin")
    _staff(db, "other-admin@example.com", "admin")

    _grant(admin_client, single=[("trash_accounts", chosen)])

    _sign_in(admin_client, "chosen-admin@example.com")
    assert admin_client.get("/admin/account-trash").status_code == 200
    _sign_in(admin_client, "other-admin@example.com")
    assert admin_client.get("/admin/account-trash").status_code == 403


def test_trashing_and_deleting_are_granted_apart(admin_client):
    from app.models import User

    db = admin_client.staff_db
    member = _staff(db, "trasher-admin@example.com", "admin")
    user = _account(db, email="half-granted@example.com")
    _grant(admin_client, single=[("trash_accounts", member)])
    _sign_in(admin_client, "trasher-admin@example.com")

    assert "notice_kind=success" in _trash_post(admin_client, "trash", [user]).headers["location"]
    refused = _trash_post(admin_client, "delete", [user])
    assert "notice_kind=error" in refused.headers["location"]
    db.expire_all()
    assert db.get(User, user.id) is not None


def test_taking_a_grant_back_closes_the_door_again(admin_client):
    db = admin_client.staff_db
    _staff(db, "briefly-admin@example.com", "admin")
    _grant(admin_client, group=["see_audit"])

    taken = _grant(admin_client)
    assert "Saved+1+change" in taken.headers["location"]

    trail = admin_client.get("/admin/admin-action/list").text
    assert "Took away from every admin the permission to see the audit trail." in trail
    _sign_in(admin_client, "briefly-admin@example.com")
    assert admin_client.get("/admin/admin-action/list", follow_redirects=False).status_code == 403


def test_support_cannot_be_given_anything(admin_client):
    db = admin_client.staff_db
    helper = _staff(db, "helper-support@example.com", "support")

    _grant(admin_client, group=["see_audit"], single=[("trash_accounts", helper)])

    page = admin_client.get("/admin/permissions").text
    assert "helper-support@example.com" not in page
    _sign_in(admin_client, "helper-support@example.com")
    assert admin_client.get("/admin/admin-action/list", follow_redirects=False).status_code == 403
    assert admin_client.get("/admin/account-trash").status_code == 403


def test_saving_the_same_permissions_changes_nothing(admin_client):
    from app.models import AdminAction

    db = admin_client.staff_db
    _staff(db, "steady-admin@example.com", "admin")
    _grant(admin_client, group=["see_audit"])
    before = db.query(AdminAction).count()

    again = _grant(admin_client, group=["see_audit"])
    assert "notice_kind=info" in again.headers["location"]
    assert db.query(AdminAction).count() == before


def test_an_unknown_permission_is_ignored(admin_client):
    from app.models import StaffGrant

    _grant(admin_client, group=["become_superadmin"])
    assert admin_client.staff_db.query(StaffGrant).count() == 0


def _bypass_post(admin_client, **form):
    return admin_client.post("/admin/limit-bypass", data=form, follow_redirects=False)


def _sign_in_as(admin_client, role):
    email = f"{role}-bypass@example.com"
    db = admin_client.staff_db
    db.add(
        AdminUser(
            id=uuid.uuid4(),
            email=email,
            password_hash=get_password_hash("their-staff-password"),
            role=role,
            is_active=True,
        )
    )
    db.commit()
    admin_client.post("/admin/login", data={"username": email, "password": "their-staff-password"})


def test_bypassing_limits_for_everyone_is_recorded_and_said_on_every_page(admin_client):
    from app import bypass
    from app.models import AdminAction

    db = admin_client.staff_db
    assert "Limits bypassed" not in admin_client.get("/admin/").text

    done = _bypass_post(admin_client, intent="everyone_on")
    assert "notice_kind=success" in done.headers["location"]

    assert bypass.for_everyone(db) is True
    switch = bypass.standing(db)
    assert switch.changed_by == "staff@example.com"
    trail = db.query(AdminAction).filter(AdminAction.model == "PlatformSwitch").one()
    assert trail.changes == {"is_on": True}
    assert trail.admin_email == "staff@example.com"
    assert 'data-everyone="on"' in admin_client.get("/admin/limit-bypass").text
    assert "Limits bypassed" in admin_client.get("/admin/user/list").text


def test_switching_everyone_off_again_is_recorded_too(admin_client):
    from app import bypass
    from app.models import AdminAction

    db = admin_client.staff_db
    _bypass_post(admin_client, intent="everyone_on")

    done = _bypass_post(admin_client, intent="everyone_off")
    assert "notice_kind=success" in done.headers["location"]

    db.expire_all()
    assert bypass.for_everyone(db) is False
    changes = [
        entry.changes
        for entry in db.query(AdminAction)
        .filter(AdminAction.model == "PlatformSwitch")
        .order_by(AdminAction.created_at)
    ]
    assert changes == [{"is_on": True}, {"is_on": False}]
    assert 'data-everyone="off"' in admin_client.get("/admin/limit-bypass").text


def test_switching_on_what_is_already_on_writes_no_second_entry(admin_client):
    from app.models import AdminAction

    db = admin_client.staff_db
    _bypass_post(admin_client, intent="everyone_on")

    again = _bypass_post(admin_client, intent="everyone_on")
    assert "notice_kind=info" in again.headers["location"]
    assert db.query(AdminAction).filter(AdminAction.model == "PlatformSwitch").count() == 1


def test_one_account_is_bypassed_by_its_email_and_stopped_from_the_list(admin_client):
    from app.models import AdminAction, User

    db = admin_client.staff_db
    user = _account(db, email="needs-room@example.com")
    other = _account(db, email="left-alone@example.com")

    done = _bypass_post(admin_client, intent="account_on", email="  Needs-Room@Example.com ")
    assert "notice_kind=success" in done.headers["location"]

    db.expire_all()
    assert db.get(User, user.id).bypass_limits is True
    assert db.get(User, other.id).bypass_limits is False
    assert db.get(User, user.id).tier == "free"
    trail = db.query(AdminAction).filter(AdminAction.row_id == str(user.id)).one()
    assert trail.changes == {"bypass_limits": True}
    page = admin_client.get("/admin/limit-bypass").text
    assert "needs-room@example.com" in page
    assert "left-alone@example.com" not in page

    stopped = _bypass_post(admin_client, intent="account_off", user_id=str(user.id))
    assert "notice_kind=success" in stopped.headers["location"]

    db.expire_all()
    assert db.get(User, user.id).bypass_limits is False
    assert "No account is bypassed on its own." in admin_client.get("/admin/limit-bypass").text


def test_an_email_that_matches_no_account_bypasses_nobody(admin_client):
    from app.models import AdminAction, User

    db = admin_client.staff_db
    _account(db, email="someone-real@example.com")

    done = _bypass_post(admin_client, intent="account_on", email="nobody@example.com")
    assert "notice_kind=error" in done.headers["location"]

    assert db.query(User).filter(User.bypass_limits.is_(True)).count() == 0
    assert db.query(AdminAction).count() == 0


def test_the_account_form_bypasses_one_account(admin_client):
    from app.models import User

    db = admin_client.staff_db
    user = _account(db, email="from-the-form@example.com")

    saved = admin_client.post(
        f"/admin/user/edit/{user.id}",
        data=_user_form(user, bypass_limits="y"),
        follow_redirects=False,
    )
    assert saved.status_code in (302, 303), saved.text

    db.expire_all()
    assert db.get(User, user.id).bypass_limits is True


@pytest.mark.parametrize("role", ["admin", "support"])
def test_only_a_superadmin_reaches_the_limit_bypass_page(admin_client, role):
    from app import bypass
    from app.models import User

    db = admin_client.staff_db
    user = _account(db, email="not-for-them@example.com")
    _sign_in_as(admin_client, role)

    assert admin_client.get("/admin/limit-bypass").status_code == 403
    assert _bypass_post(admin_client, intent="everyone_on").status_code == 403
    assert _bypass_post(admin_client, intent="account_on", email=user.email).status_code == 403
    assert "Limit bypass" not in admin_client.get("/admin/").text

    db.expire_all()
    assert bypass.for_everyone(db) is False
    assert db.get(User, user.id).bypass_limits is False


@pytest.mark.parametrize("role", ["admin", "support"])
def test_only_a_superadmin_can_tick_the_bypass_on_an_account(admin_client, role):
    from app.models import User

    db = admin_client.staff_db
    user = _account(db, email="form-refused@example.com")
    _sign_in_as(admin_client, role)

    refused = admin_client.post(
        f"/admin/user/edit/{user.id}",
        data=_user_form(user, bypass_limits="y"),
        follow_redirects=False,
    )
    assert refused.status_code not in (302, 303)

    db.expire_all()
    assert db.get(User, user.id).bypass_limits is False


def test_another_role_saving_a_bypassed_account_leaves_the_bypass_alone(admin_client):
    from app.models import User

    db = admin_client.staff_db
    user = _account(db, email="already-bypassed@example.com")
    user.bypass_limits = True
    db.commit()
    _sign_in_as(admin_client, "admin")

    saved = admin_client.post(
        f"/admin/user/edit/{user.id}",
        data=_user_form(user, tier="pro", bypass_limits="y"),
        follow_redirects=False,
    )
    assert saved.status_code in (302, 303), saved.text

    db.expire_all()
    changed = db.get(User, user.id)
    assert changed.tier == "pro"
    assert changed.bypass_limits is True


def test_staff_who_cannot_switch_it_are_still_told_it_is_on(admin_client):
    _bypass_post(admin_client, intent="everyone_on")
    _sign_in_as(admin_client, "support")

    page = admin_client.get("/admin/user/list").text
    assert "Limits bypassed" in page
    assert "/admin/limit-bypass" not in page


@pytest.fixture
def staff_panel(db_session, monkeypatch):
    bind = db_session.get_bind()
    engine = getattr(bind, "engine", bind)
    staff_sessions = sessionmaker(bind=engine)
    monkeypatch.setattr(panel, "SessionLocal", staff_sessions)
    monkeypatch.setattr(panel, "engine", engine)

    staff_db = staff_sessions()
    for email, role in (("staff@example.com", "superadmin"), ("viewer@example.com", "viewer")):
        staff_db.add(
            AdminUser(
                id=uuid.uuid4(),
                email=email,
                password_hash=get_password_hash("staffpassword"),
                role=role,
                is_active=True,
            )
        )
    owner = User(
        id=uuid.uuid4(),
        email="owner@example.com",
        username="owner",
        password_hash=get_password_hash("ownerpassword"),
    )
    workspace = Workspace(id=uuid.uuid4(), name="Vision", slug="vision", created_by=owner.id)
    staff_db.add_all(
        [
            owner,
            workspace,
            Membership(user_id=owner.id, workspace_id=workspace.id, role="admin"),
            APIKey(
                id=uuid.uuid4(),
                user_id=owner.id,
                name="laptop",
                prefix="visdom_live",
                hashed_key="not-a-real-hash",
            ),
        ]
    )
    staff_db.commit()

    app = FastAPI()
    panel.mount_admin(app, secret_key="test-secret-for-the-admin-session")
    with TestClient(app) as client:

        def sign_in(email):
            answer = client.post(
                "/admin/login",
                data={"username": email, "password": "staffpassword"},
                follow_redirects=False,
            )
            assert answer.status_code in (302, 303), answer.text
            return client

        sign_in.workspace_id = workspace.id
        sign_in.owner_id = owner.id
        yield sign_in
    staff_db.close()


@pytest.mark.parametrize("path,what", PAGES)
def test_every_staff_page_renders(staff_panel, path, what):
    response = staff_panel("staff@example.com").get(path, follow_redirects=False)
    assert response.status_code == 200, f"{what} at {path}: {response.status_code}"
    assert response.text.strip(), f"{what} rendered nothing"


def test_the_detail_pages_render(staff_panel):
    client = staff_panel("staff@example.com")
    for path in (
        f"/admin/workspace/details/{staff_panel.workspace_id}",
        f"/admin/user/details/{staff_panel.owner_id}",
    ):
        assert client.get(path, follow_redirects=False).status_code == 200, path


def test_a_viewer_is_not_served_the_cleanup_page(staff_panel):
    response = staff_panel("viewer@example.com").get("/admin/janitor", follow_redirects=False)
    assert response.status_code == 403


def test_a_viewer_does_not_see_invites_keys_or_links_on_a_workspace(staff_panel):
    db = panel.SessionLocal()
    db.add(WorkspaceInvite(workspace_id=staff_panel.workspace_id, email="guest@example.com", role="read"))
    db.commit()
    db.close()
    path = f"/admin/workspace/details/{staff_panel.workspace_id}"

    page = staff_panel("viewer@example.com").get(path, follow_redirects=False)
    assert page.status_code == 200
    assert "guest@example.com" not in page.text
    assert "hidden" in page.text

    page = staff_panel("staff@example.com").get(path, follow_redirects=False)
    assert "guest@example.com" in page.text


def test_overview_links_follow_where_the_panel_is_mounted(db_session, monkeypatch):
    bind = db_session.get_bind()
    engine = getattr(bind, "engine", bind)
    staff_sessions = sessionmaker(bind=engine)
    monkeypatch.setattr(panel, "SessionLocal", staff_sessions)
    monkeypatch.setattr(panel, "engine", engine)
    db = staff_sessions()
    db.add(
        AdminUser(
            id=uuid.uuid4(),
            email="boss@example.com",
            password_hash=get_password_hash("staffpassword"),
            role="superadmin",
            is_active=True,
        )
    )
    db.commit()
    db.close()

    app = FastAPI()
    panel.mount_admin(app, secret_key="test-secret-for-the-admin-session", base_url="/staff")
    with TestClient(app) as client:
        client.post("/staff/login", data={"username": "boss@example.com", "password": "staffpassword"})
        page = client.get("/staff/", follow_redirects=False)
    assert page.status_code == 200
    assert "/staff/user/list" in page.text
    assert "/admin/user/list" not in page.text


def test_a_deleted_account_is_named_by_email_and_username(admin_client):
    from app.models import AdminAction

    db = admin_client.staff_db
    db.add(
        AdminAction(
            id=uuid.uuid4(),
            action="delete",
            model="User",
            row_id=str(uuid.uuid4()),
            changes={"email": "gone@example.com", "username": "gone-user"},
        )
    )
    db.commit()

    trail = admin_client.get("/admin/admin-action/list", follow_redirects=False)
    assert trail.status_code == 200
    assert "Deleted account gone@example.com (gone-user) for good." in trail.text


def test_a_deleted_account_with_no_name_kept_does_not_show_its_id(admin_client):
    from app.models import AdminAction

    row_id = str(uuid.uuid4())
    db = admin_client.staff_db
    db.add(AdminAction(id=uuid.uuid4(), action="delete", model="User", row_id=row_id, changes={}))
    db.commit()

    trail = admin_client.get("/admin/admin-action/list", follow_redirects=False)
    assert trail.status_code == 200
    assert "Deleted account (name not recorded) for good." in trail.text
    assert row_id not in trail.text


@pytest.mark.parametrize("role", ["viewer", "support", "admin", "superadmin"])
def test_contact_inbox_permissions_and_order(admin_client, role):
    from datetime import timedelta

    from app.models import ContactMessage

    db = admin_client.staff_db
    now = utcnow()
    older = ContactMessage(name="Ana", email="ana@fossasia.org", topic="General", message="Hello", created_at=now)
    newer = ContactMessage(name="Raj", email="raj@fossasia.org", topic="Billing", message="Question",
                           created_at=now + timedelta(minutes=1), sender_key="private-key")
    db.add_all([older, newer])
    db.commit()
    _sign_in_as(admin_client, role)
    inbox = "/admin/contact-message"
    listing = admin_client.get(f"{inbox}/list")
    details = admin_client.get(f"{inbox}/details/{newer.id}")
    update = f"{inbox}/edit/{newer.id}"
    if role == "viewer":
        saved = admin_client.post(update, data={"handled": "y"})
        assert listing.status_code == details.status_code == saved.status_code == 403
        return
    assert listing.status_code == details.status_code == 200
    assert listing.text.index("raj@fossasia.org") < listing.text.index("ana@fossasia.org")
    assert "Question" in details.text and "private-key" not in details.text
    assert admin_client.get(f"{inbox}/create").status_code == 403
    assert admin_client.delete(f"{inbox}/delete?pks={newer.id}").status_code == 403
    for form, expected in (({"handled": "y", "message": "replacement"}, True), ({}, False)):
        assert admin_client.post(update, data=form, follow_redirects=False).status_code in (302, 303)
        db.refresh(newer)
        assert newer.handled is expected
        assert newer.message == "Question"
