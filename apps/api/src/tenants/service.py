from uuid import uuid4

from sqlmodel.ext.asyncio.session import AsyncSession

from auth.schemas import Access, CurrentUser
from core.errors import NotFoundError
from database.db_engine import set_tenant
from database.schema import CreditAccount, Membership, Tenant
from tenants.repository import memberships_for_user
from tenants.schemas import TenantCreate, TenantDetail, TenantSummary, TenantUpdate


class TenantService:
    async def create(
        self, session: AsyncSession, user: CurrentUser, data: TenantCreate
    ) -> TenantDetail:
        """Sign-up needs no special function: scope to the new id, then insert."""
        tenant_id = uuid4()
        website = str(data.website_url) if data.website_url else None
        set_tenant(session, tenant_id)
        session.add(Tenant(id=tenant_id, name=data.name, website_url=website))
        await session.flush()
        session.add(
            Membership(
                tenant_id=tenant_id,
                user_id=user.id,
                role="owner",
                email=user.email,
                name=user.name,
            )
        )
        session.add(CreditAccount(tenant_id=tenant_id))
        await session.commit()
        return TenantDetail(id=tenant_id, name=data.name, role="owner", website_url=website)

    async def list_for(self, session: AsyncSession, user: CurrentUser) -> list[TenantSummary]:
        rows = await memberships_for_user(session, user.id)
        return [TenantSummary(id=r.tenant_id, name=r.tenant_name, role=r.role) for r in rows]

    async def get(self, access: Access) -> TenantDetail:
        tenant = await access.session.get(Tenant, access.tenant_id)
        if tenant is None:
            raise NotFoundError("account not found")
        return TenantDetail(
            id=tenant.id, name=tenant.name, role=access.role, website_url=tenant.website_url
        )

    async def update(self, access: Access, data: TenantUpdate) -> TenantDetail:
        tenant = await access.session.get(Tenant, access.tenant_id)
        if tenant is None:
            raise NotFoundError("account not found")
        website = str(data.website_url) if data.website_url else None
        tenant.name = data.name
        tenant.website_url = website
        await access.session.commit()
        return TenantDetail(
            id=access.tenant_id, name=data.name, role=access.role, website_url=website
        )

    async def sync_name(self, session: AsyncSession, user: CurrentUser) -> None:
        """Copy the name in the login token to every membership, one tenant at a time."""
        rows = await memberships_for_user(session, user.id)
        await session.commit()
        for row in rows:
            set_tenant(session, row.tenant_id)
            membership = await session.get(Membership, (row.tenant_id, user.id))
            if membership is not None:
                membership.name = user.name
            await session.commit()
