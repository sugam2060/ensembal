"""What people see and do with credit. Spending it is in ledger.py."""

from uuid import UUID

from sqlmodel.ext.asyncio.session import AsyncSession

from billing import repository
from billing.schemas import Call, CreditOverview, Wallet
from core.config import get_settings
from core.errors import ConflictError, InsufficientCreditError, NotFoundError
from database.db_engine import TENANT_KEY
from database.schema import Assistant, AssistantCredit, CreditAccount, CreditTransfer

RECENT = 20


class CreditService:
    async def overview(self, session: AsyncSession, tenant_id: UUID) -> CreditOverview:
        account = await session.get(CreditAccount, tenant_id)
        if account is None or account.balance_nanos is None or account.allocated_nanos is None:
            raise NotFoundError("account not found")
        return CreditOverview(
            credit_nanos=get_settings().credit_nanos,
            balance_nanos=account.balance_nanos,
            allocated_nanos=account.allocated_nanos,
            unallocated_nanos=account.balance_nanos - account.allocated_nanos,
            assistants=[
                Wallet(
                    assistant_id=r.id,
                    name=r.name,
                    balance_nanos=r.balance_nanos,
                    held_nanos=r.held_nanos,
                    spent_nanos=r.spent_nanos,
                )
                for r in await repository.assistant_wallets(session)
            ],
            recent=[
                Call(
                    id=r.id,
                    assistant_name=r.assistant_name,
                    purpose=r.purpose,
                    model=r.model,
                    status=r.status,
                    cost_nanos=r.actual_nanos,
                    created_at=r.created_at,
                )
                for r in await repository.recent_calls(session, RECENT)
            ],
        )

    async def require_credit(self, session: AsyncSession, assistant_id: UUID) -> None:
        """No credit, no AI: checked before work starts. Each paid call still holds its own."""
        wallet = await session.get(AssistantCredit, (session.info[TENANT_KEY], assistant_id))
        if wallet is None or (wallet.balance_nanos or 0) <= (wallet.held_nanos or 0):
            raise InsufficientCreditError("this assistant does not have enough credit")

    async def available(self, session: AsyncSession, assistant_id: UUID) -> int:
        """What the assistant can still spend, in nano-USD."""
        wallet = await session.get(AssistantCredit, (session.info[TENANT_KEY], assistant_id))
        if wallet is None:
            return 0
        return (wallet.balance_nanos or 0) - (wallet.held_nanos or 0)

    async def widget_limit(
        self, session: AsyncSession, assistant_id: UUID
    ) -> tuple[int | None, int]:
        """(most website visitors may spend a day, spent today), in nano-USD."""
        return await repository.widget_limit(session, assistant_id)

    async def set_widget_limit(
        self, session: AsyncSession, assistant_id: UUID, nanos: int | None
    ) -> None:
        """The caller commits."""
        if not await repository.set_widget_limit(session, assistant_id, nanos):
            raise ConflictError("give this assistant credit first")

    async def allocate(
        self,
        session: AsyncSession,
        tenant_id: UUID,
        assistant_id: UUID,
        amount: int,
        actor_id: str,
    ) -> CreditOverview:
        """Move credit to an assistant, or back with a negative amount."""
        # RLS hides other accounts' assistants, so theirs is "not found" too.
        if await session.get(Assistant, assistant_id) is None:
            raise NotFoundError("assistant not found")
        if not await repository.reserve_for_assistant(session, tenant_id, amount):
            raise ConflictError("not enough unallocated credit")
        if not await repository.add_to_wallet(session, tenant_id, assistant_id, amount):
            await session.rollback()
            raise ConflictError("the assistant does not have that much unused credit")
        session.add(
            CreditTransfer(
                tenant_id=tenant_id,
                assistant_id=assistant_id,
                amount_nanos=amount,
                actor_id=actor_id,
            )
        )
        await session.commit()
        return await self.overview(session, tenant_id)
