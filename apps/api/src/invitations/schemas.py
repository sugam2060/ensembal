from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, model_validator

from auth.schemas import AccountRole, WorkspaceRole

EmailStatus = Literal["queued", "sent", "failed"]


class Grant(BaseModel):
    assistant_id: UUID
    role: WorkspaceRole


class InvitationCreate(BaseModel):
    email: EmailStr
    account_role: Literal["admin", "member"] = "member"
    workspaces: list[Grant] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def check_workspaces(self) -> Self:
        if self.account_role == "admin" and self.workspaces:
            raise ValueError("an admin already has every workspace")
        if len({g.assistant_id for g in self.workspaces}) != len(self.workspaces):
            raise ValueError("a workspace is listed twice")
        return self


class InvitationSummary(BaseModel):
    id: UUID
    email: str
    account_role: str
    expires_at: datetime
    email_status: EmailStatus | None


class InvitationAccept(BaseModel):
    token: str = Field(min_length=20, max_length=200)


class Joined(BaseModel):
    tenant_id: UUID
    role: AccountRole
