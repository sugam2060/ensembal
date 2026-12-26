from typing import Literal

from pydantic import BaseModel

from auth.schemas import AccountRole, WorkspaceRole


class Member(BaseModel):
    user_id: str
    email: str
    name: str
    role: AccountRole


class RoleChange(BaseModel):
    role: Literal["admin", "member"]  # nobody can be made owner


class WorkspaceGrant(BaseModel):
    role: WorkspaceRole


class WorkspaceMember(Member):
    workspace_role: WorkspaceRole
