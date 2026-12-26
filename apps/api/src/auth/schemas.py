from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from sqlmodel.ext.asyncio.session import AsyncSession

AccountRole = Literal["owner", "admin", "member"]
WorkspaceRole = Literal["editor", "viewer"]

MANAGERS: frozenset[str] = frozenset({"owner", "admin"})  # reach every workspace


@dataclass(frozen=True)
class CurrentUser:
    id: str
    email: str  # lower case
    name: str


@dataclass(frozen=True)
class Access:
    """A user inside one account. The session is already scoped to that tenant."""

    session: AsyncSession
    user: CurrentUser
    tenant_id: UUID
    role: AccountRole


@dataclass(frozen=True)
class WorkspaceAccess(Access):
    assistant_id: UUID
    can_edit: bool
