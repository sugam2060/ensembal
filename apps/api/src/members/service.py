from typing import cast

from auth.schemas import Access, AccountRole, WorkspaceAccess, WorkspaceRole
from core.errors import ConflictError, ForbiddenError, NotFoundError
from database.schema import AssistantMember, Membership
from invitations.repository import revoke_pending
from members.repository import all_members, remove_workspace_roles, workspace_members
from members.schemas import Member, WorkspaceMember


def to_member(row: Membership) -> Member:
    return Member(
        user_id=row.user_id, email=row.email, name=row.name, role=cast(AccountRole, row.role)
    )


class MemberService:
    async def _get(self, access: Access, user_id: str) -> Membership:
        """Locked until commit, so its role cannot change between the check and the write."""
        key = (access.tenant_id, user_id)
        row = await access.session.get(Membership, key, with_for_update=True)
        if row is None:
            raise NotFoundError("member not found")
        return row

    async def list_all(self, access: Access) -> list[Member]:
        return [to_member(m) for m in await all_members(access.session)]

    async def change_role(self, access: Access, user_id: str, role: str) -> Member:
        """The route allows only the owner: every change here makes or unmakes an admin."""
        member = await self._get(access, user_id)
        if member.role == "owner":
            raise ForbiddenError("the owner cannot be changed")
        if role == "admin":
            # Admins need no workspace rows. Dropping them means a later demotion
            # does not silently bring old access back.
            await remove_workspace_roles(access.session, user_id)
        member.role = role
        access.session.add(member)
        await access.session.commit()
        return to_member(member)

    async def remove(self, access: Access, user_id: str) -> None:
        member = await self._get(access, user_id)
        if member.role == "owner":
            raise ForbiddenError("the owner cannot be removed")
        if member.role == "admin" and access.role != "owner":
            raise ForbiddenError("only the owner can remove an admin")
        await revoke_pending(access.session, member.email.lower())
        await access.session.delete(member)  # workspace roles cascade
        await access.session.commit()

    async def list_workspace(self, access: WorkspaceAccess) -> list[WorkspaceMember]:
        rows = await workspace_members(access.session, access.assistant_id)
        return [
            WorkspaceMember(**to_member(m).model_dump(), workspace_role=cast(WorkspaceRole, role))
            for m, role in rows
        ]

    async def set_workspace_role(
        self, access: WorkspaceAccess, user_id: str, role: WorkspaceRole
    ) -> None:
        member = await self._get(access, user_id)
        if member.role != "member":
            raise ConflictError("owners and admins already have every workspace")
        row = await access.session.get(AssistantMember, (access.assistant_id, user_id))
        if row is None:
            row = AssistantMember(
                tenant_id=access.tenant_id,
                assistant_id=access.assistant_id,
                user_id=user_id,
                role=role,
            )
        row.role = role
        access.session.add(row)
        await access.session.commit()

    async def remove_workspace_role(self, access: WorkspaceAccess, user_id: str) -> None:
        row = await access.session.get(AssistantMember, (access.assistant_id, user_id))
        if row is None:
            raise NotFoundError("member not found")
        await access.session.delete(row)
        await access.session.commit()
