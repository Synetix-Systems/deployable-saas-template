from typing import Any

from fastapi import APIRouter
from sqlmodel import col, func, select

from app.api.deps import CurrentAdmin, CurrentUser, SessionDep
from app.models import User, UserMe, UsersPublic

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/", response_model=UsersPublic)
def read_users(
    session: SessionDep, admin: CurrentAdmin, skip: int = 0, limit: int = 100
) -> Any:
    """
    Retrieve the people in your organization who signed in to this app.
    """
    mine = col(User.organization_id) == admin.organization_id
    count = session.exec(select(func.count()).select_from(User).where(mine)).one()
    users = session.exec(
        select(User)
        .where(mine)
        .order_by(col(User.created_at).desc())
        .offset(skip)
        .limit(limit)
    ).all()
    return UsersPublic.model_validate({"data": users, "count": count})


@router.get("/me", response_model=UserMe)
def read_user_me(current_user: CurrentUser) -> Any:
    """
    Get current user.
    """
    return current_user
