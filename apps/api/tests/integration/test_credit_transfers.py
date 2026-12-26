"""Amounts past 2,147,483,647 nano-USD (about 214 credits) do not fit a 32-bit integer."""

import pytest
from tests.integration.credit_helpers import CREDIT, funded_account, money

from billing import ledger
from billing.money import Price, Usage
from billing.service import CreditService
from database.db_engine import get_session_factory, set_tenant

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("database")]


@pytest.mark.parametrize("credits", [1, 214, 215, 500, 2000])
async def test_any_amount_can_be_given_and_taken_back(credits: int) -> None:
    tenant_id, [assistant] = await funded_account(2000, "A")
    amount = credits * CREDIT

    for moved in (amount, -amount):
        async with get_session_factory()() as session:
            set_tenant(session, tenant_id)
            await CreditService().allocate(session, tenant_id, assistant, moved, "test")

    balance, allocated, wallets = await money(tenant_id)
    assert (balance, allocated, wallets[assistant]) == (2000 * CREDIT, 0, (0, 0))


async def test_a_large_hold_can_be_taken_and_settled() -> None:
    """A long document: 500 pages is $6.25."""
    tenant_id, [assistant] = await funded_account(2000, "A")
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        await CreditService().allocate(session, tenant_id, assistant, 1000 * CREDIT, "test")
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        # Above the daily limit a new assistant starts with.
        await CreditService().set_widget_limit(session, assistant, None)
        await session.commit()
    price = Price(input=0, output=12_500_000, cached_input=0, cache_write=0)
    sessions = get_session_factory()

    held = await ledger.hold(
        sessions,
        ledger.Payer(tenant_id, assistant),
        purpose="parse",
        model="llamaparse-agentic",
        price=price,
        markup_percent=100,
        amount=500 * 12_500_000,
        from_widget=True,
    )
    cost = await ledger.settle(sessions, tenant_id, held, Usage(input=0, output=400))

    assert cost == 400 * 12_500_000
    balance, _, wallets = await money(tenant_id)
    assert balance == 2000 * CREDIT - cost and wallets[assistant] == (1000 * CREDIT - cost, 0)
