
"""
Internal resolve endpoints used by the visdom server's workspace manager to map
a caller + workspace slug to a workspace id and the caller's role. Two callers:
the programmatic write path (API key) and the browser read path (session token).
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.dependencies import (
    enforce_api_key_workspace_scope,
    get_api_key,
    get_current_user,
    get_db,
)
from app.models import APIKey, Membership, User, Workspace
from app.usage import storage_refusal, workspace_memory_limit

router = APIRouter(prefix="/visdom", tags=["visdom"])


class VisdomResolveRequest(BaseModel):
    workspace_slug: str


class VisdomResolveResponse(BaseModel):
    workspace_id: str
    role: str
    allowed: bool
    storage_full: Optional[str] = None
    memory_limit: Optional[int] = None


def _lookup_workspace(db: Session, workspace_slug: str) -> Workspace:
    workspace = db.query(Workspace).filter(Workspace.slug == workspace_slug).first()
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found."
        )
    _refuse_if_unavailable(workspace)
    return workspace


def _refuse_if_unavailable(workspace: Workspace) -> None:
    """Stop a suspended or trashed workspace being read from or written to.

    Both paths into visdom resolve through here, so this is the one place that
    has to say no. A trashed workspace answers the same way a suspended one
    does rather than as missing, because its members are better served knowing
    it still exists and can be restored.

    visdom caches a resolve for its own interval, so this takes effect once
    that expires rather than at once, and a socket already open never resolves
    again. Neither leaves a workspace reachable for long, and neither lets a
    new one in.
    """
    if workspace.trashed_at is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This workspace is in the trash. Ask an administrator to restore it.",
        )
    if not workspace.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This workspace has been suspended. Contact an administrator.",
        )


def _active_membership_role(db: Session, workspace_id, user_id) -> str:
    membership = (
        db.query(Membership)
        .filter(
            Membership.workspace_id == workspace_id,
            Membership.user_id == user_id,
            Membership.status == "active",
        )
        .first()
    )
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not an active member of this workspace.",
        )
    return membership.role


@router.post("/resolve", response_model=VisdomResolveResponse)
def resolve_workspace(
    payload: VisdomResolveRequest,
    key_record: APIKey = Depends(get_api_key),
    db: Session = Depends(get_db),
):
    """
    Write path (python client). Resolves an API key + workspace slug to that
    workspace's id and the key owner's role, validating the key's workspace-scope
    binding and active membership. The role lets visdom map viewer to read-only,
    and ``storage_full`` says why new plots are refused once the owner's plan is
    out of storage. ``memory_limit`` is how many bytes visdom may hold in memory
    for the workspace under that plan.
    """
    workspace = _lookup_workspace(db, payload.workspace_slug)
    enforce_api_key_workspace_scope(db, key_record, workspace.id)
    role = _active_membership_role(db, workspace.id, key_record.user_id)
    return VisdomResolveResponse(
        workspace_id=str(workspace.id),
        role=role,
        allowed=True,
        storage_full=storage_refusal(db, workspace),
        memory_limit=workspace_memory_limit(db, workspace),
    )


@router.post("/resolve-session", response_model=VisdomResolveResponse)
def resolve_session(
    payload: VisdomResolveRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Browser read path. Resolves a logged-in user (from the session access token,
    which visdom forwards as a bearer token) + workspace slug to that workspace's
    id and the user's role, requiring active membership. ``storage_full`` is
    answered here too, so that space freed from the browser lifts the refusal.
    """
    workspace = _lookup_workspace(db, payload.workspace_slug)
    role = _active_membership_role(db, workspace.id, current_user.id)
    return VisdomResolveResponse(
        workspace_id=str(workspace.id),
        role=role,
        allowed=True,
        storage_full=storage_refusal(db, workspace),
        memory_limit=workspace_memory_limit(db, workspace),
    )
