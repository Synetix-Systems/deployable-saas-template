import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from sqlmodel import Session, col, func, select

from app.api.deps import CurrentUser, SessionDep
from app.models import (
    Item,
    ItemCreate,
    ItemPublic,
    ItemsPublic,
    ItemUpdate,
    Message,
    User,
)

router = APIRouter(prefix="/items", tags=["items"])


def get_item(session: Session, user: User, id: uuid.UUID) -> Item:
    """Get an item of the user's organization. Others look like they do not exist."""
    item = session.exec(
        select(Item).where(Item.id == id, Item.organization_id == user.organization_id)
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    return item


def get_editable_item(session: Session, user: User, id: uuid.UUID) -> Item:
    item = get_item(session, user, id)
    if user.role != "admin" and item.owner_id != user.id:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    return item


@router.get("/", response_model=ItemsPublic)
def read_items(
    session: SessionDep, current_user: CurrentUser, skip: int = 0, limit: int = 100
) -> Any:
    """
    Retrieve the items of your organization.
    """
    mine = col(Item.organization_id) == current_user.organization_id
    count = session.exec(select(func.count()).select_from(Item).where(mine)).one()
    items = session.exec(
        select(Item)
        .where(mine)
        .order_by(col(Item.created_at).desc())
        .offset(skip)
        .limit(limit)
    ).all()
    return ItemsPublic.model_validate({"data": items, "count": count})


@router.get("/{id}", response_model=ItemPublic)
def read_item(session: SessionDep, current_user: CurrentUser, id: uuid.UUID) -> Any:
    """
    Get item by ID.
    """
    return get_item(session, current_user, id)


@router.post("/", response_model=ItemPublic)
def create_item(
    *, session: SessionDep, current_user: CurrentUser, item_in: ItemCreate
) -> Any:
    """
    Create new item.
    """
    item = Item.model_validate(
        item_in,
        update={
            "owner_id": current_user.id,
            "organization_id": current_user.organization_id,
        },
    )
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


@router.put("/{id}", response_model=ItemPublic)
def update_item(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    id: uuid.UUID,
    item_in: ItemUpdate,
) -> Any:
    """
    Update an item. Only its owner or an admin can do this.
    """
    item = get_editable_item(session, current_user, id)
    item.sqlmodel_update(item_in.model_dump(exclude_unset=True))
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


@router.delete("/{id}")
def delete_item(
    session: SessionDep, current_user: CurrentUser, id: uuid.UUID
) -> Message:
    """
    Delete an item. Only its owner or an admin can do this.
    """
    item = get_editable_item(session, current_user, id)
    session.delete(item)
    session.commit()
    return Message(message="Item deleted successfully")
