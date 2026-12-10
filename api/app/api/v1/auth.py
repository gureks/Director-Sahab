from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.security import (
    AuthContext,
    create_access_token,
    get_auth_context,
    verify_password,
)
from app.models.tables import User, WorkspaceMember
from app.schemas.auth import LoginRequest, TokenResponse, UserMeResponse

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    """Authenticate a user and return a workspace-scoped JWT."""
    stmt = (
        select(User, WorkspaceMember.workspace_id, WorkspaceMember.role)
        .join(WorkspaceMember, WorkspaceMember.user_id == User.id)
        .where(User.email == payload.email)
        .limit(1)
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    user, workspace_id, role = row
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    token = create_access_token(
        user_id=user.id,
        email=user.email,
        workspace_id=workspace_id,
        role=role,
    )
    return TokenResponse(
        access_token=token,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        workspace_id=workspace_id,
        role=role,
    )


@router.get("/me", response_model=UserMeResponse)
async def me(auth: AuthContext = Depends(get_auth_context)) -> UserMeResponse:
    """Return the authenticated user's profile and active workspace."""
    return UserMeResponse(
        user_id=auth.user.id,
        email=auth.user.email,
        full_name=auth.user.full_name,
        workspace_id=auth.workspace_id,
        role=auth.role,
    )
