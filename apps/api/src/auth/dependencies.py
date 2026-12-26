"""The only place permissions are decided. Roles are read on each request, never from the JWT."""

from typing import Annotated, cast
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from auth.repository import assistant_exists, find_membership, find_workspace_role
from auth.schemas import MANAGERS, Access, AccountRole, CurrentUser, WorkspaceAccess
from auth.tokens import decode_token
from core.errors import ForbiddenError, NotFoundError
from database.db_engine import set_tenant
from database.dependencies import SessionDep

bearer = HTTPBearer(auto_error=False)


# A plain def: fetching the signing keys blocks, so FastAPI runs this in a thread.
def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> CurrentUser:
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED, "not signed in", headers={"WWW-Authenticate": "Bearer"}
    )
    if credentials is None:
        raise unauthorized
    try:
        claims = decode_token(credentials.credentials)
    except jwt.PyJWKClientConnectionError as error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "login unavailable") from error
    except jwt.PyJWTError as error:
        raise unauthorized from error

    email = claims.get("email")
    if not isinstance(email, str) or not email:
        raise unauthorized
    if claims.get("email_verified") is not True:
        raise ForbiddenError("verify your email first")
    return CurrentUser(id=claims["sub"], email=email.lower(), name=str(claims.get("name") or ""))


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]


async def get_access(tenant_id: UUID, user: CurrentUserDep, session: SessionDep) -> Access:
    """Any member of the account. Outsiders get 404, so ids are not confirmed."""
    set_tenant(session, tenant_id)
    membership = await find_membership(session, tenant_id, user.id)
    if membership is None:
        raise NotFoundError("account not found")
    return Access(session, user, tenant_id, cast(AccountRole, membership.role))


MemberAccess = Annotated[Access, Depends(get_access)]


def require_manager(access: MemberAccess) -> Access:
    if access.role not in MANAGERS:
        raise ForbiddenError("only an owner or admin can do this")
    return access


def require_owner(access: MemberAccess) -> Access:
    if access.role != "owner":
        raise ForbiddenError("only the owner can do this")
    return access


ManagerAccess = Annotated[Access, Depends(require_manager)]
OwnerAccess = Annotated[Access, Depends(require_owner)]


async def get_workspace_access(assistant_id: UUID, access: MemberAccess) -> WorkspaceAccess:
    """Read access to one workspace. No access and no such workspace look the same."""
    can_edit = access.role in MANAGERS
    if not await assistant_exists(access.session, assistant_id):
        raise NotFoundError("workspace not found")
    if not can_edit:
        role = await find_workspace_role(access.session, assistant_id, access.user.id)
        if role is None:
            raise NotFoundError("workspace not found")
        can_edit = role == "editor"
    return WorkspaceAccess(
        access.session, access.user, access.tenant_id, access.role, assistant_id, can_edit
    )


ViewerAccess = Annotated[WorkspaceAccess, Depends(get_workspace_access)]


def require_editor(access: ViewerAccess) -> WorkspaceAccess:
    if not access.can_edit:
        raise ForbiddenError("you have read-only access to this workspace")
    return access


# Not used by a route yet: editing instructions and documents arrives with step 3.
EditorAccess = Annotated[WorkspaceAccess, Depends(require_editor)]
