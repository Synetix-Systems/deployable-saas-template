import uuid
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import DateTime
from sqlmodel import Field, Relationship, SQLModel


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


# Synetix ID owns organizations, users and roles. The rows below are local
# copies that each sign-in and each token refresh update (see app.core.auth).


class OrganizationPublic(SQLModel):
    id: uuid.UUID
    name: str


class Organization(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    # `org_id` token claim. The only safe key: names and slugs can change.
    external_id: str = Field(unique=True, index=True, max_length=255)
    name: str = Field(max_length=255)
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),  # type: ignore
    )


class UserBase(SQLModel):
    email: str = Field(max_length=255)
    full_name: str | None = Field(default=None, max_length=255)
    role: str = Field(default="user", max_length=50)


class User(UserBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    # `sub` token claim. Never look up a user by email: an email can change owner.
    sub: str = Field(unique=True, index=True, max_length=255)
    organization_id: uuid.UUID = Field(
        foreign_key="organization.id", index=True, ondelete="CASCADE"
    )
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),  # type: ignore
    )
    organization: Organization = Relationship()


class UserPublic(UserBase):
    id: uuid.UUID
    role: Literal["admin", "user"]
    created_at: datetime


class UserMe(UserPublic):
    organization: OrganizationPublic


class UsersPublic(SQLModel):
    data: list[UserPublic]
    count: int


class AuthSession(SQLModel, table=True):
    __tablename__ = "auth_session"

    # SHA-256 of the cookie value, so a database leak gives no usable cookies.
    id: str = Field(primary_key=True, max_length=64)
    user_id: uuid.UUID = Field(foreign_key="user.id", index=True, ondelete="CASCADE")
    refresh_token: str | None = None  # encrypted
    # When to ask Synetix ID again for the role and the access of the user.
    refresh_at: datetime = Field(sa_type=DateTime(timezone=True))  # type: ignore
    expires_at: datetime = Field(sa_type=DateTime(timezone=True))  # type: ignore
    user: User = Relationship()


# Every table that holds customer data needs `organization_id`, and every query
# on it must filter by the organization of the current user. Copy this pattern.
class ItemBase(SQLModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)


class ItemCreate(ItemBase):
    pass


class ItemUpdate(ItemBase):
    title: str | None = Field(default=None, min_length=1, max_length=255)  # type: ignore


class Item(ItemBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    created_at: datetime | None = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),  # type: ignore
    )
    organization_id: uuid.UUID = Field(
        foreign_key="organization.id", index=True, ondelete="CASCADE"
    )
    owner_id: uuid.UUID = Field(foreign_key="user.id", ondelete="CASCADE")


class ItemPublic(ItemBase):
    id: uuid.UUID
    owner_id: uuid.UUID
    created_at: datetime | None = None


class ItemsPublic(SQLModel):
    data: list[ItemPublic]
    count: int


class Message(SQLModel):
    message: str
