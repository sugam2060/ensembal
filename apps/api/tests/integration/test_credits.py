"""Credit: allocation, holds and settlement against a real Postgres."""

import asyncio
import random
from uuid import UUID

import pytest
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, HumanMessage
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlmodel import select
from tests.integration.credit_helpers import CREDIT, funded_account, money

from billing import ledger
from billing.money import Price, Usage
from billing.service import CreditService
from core.config import get_settings
from core.errors import ConflictError, InsufficientCreditError, NotFoundError
from database.db_engine import get_session_factory, set_tenant
from database.schema import CreditReservation
from llm import factory

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("database")]

PRICE = Price(input=2000, output=10000, cached_input=100, cache_write=2500)
service = CreditService()


async def allocate(tenant_id: UUID, assistant_id: UUID, credits: int) -> None:
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        await service.allocate(session, tenant_id, assistant_id, credits * CREDIT, "tester")


async def hold(
    tenant_id: UUID, assistant_id: UUID, amount: int, *, from_widget: bool = False
) -> UUID:
    return await ledger.hold(
        get_session_factory(),
        ledger.Payer(tenant_id, assistant_id),
        purpose="answer",
        model="claude-sonnet-5-6",
        price=PRICE,
        markup_percent=100,
        amount=amount,
        from_widget=from_widget,
    )


async def settle(tenant_id: UUID, reservation_id: UUID, usage: Usage | None) -> None:
    await ledger.settle(get_session_factory(), tenant_id, reservation_id, usage)


async def test_the_organization_divides_its_credit_and_keeps_the_rest() -> None:
    tenant_id, (a, b, c, d) = await funded_account(100, "A", "B", "C", "D")

    for assistant, credits in ((a, 20), (b, 20), (c, 10), (d, 10)):
        await allocate(tenant_id, assistant, credits)

    balance, allocated, wallets = await money(tenant_id)
    assert (balance, allocated) == (100 * CREDIT, 60 * CREDIT)
    assert wallets[a] == (20 * CREDIT, 0) and wallets[d] == (10 * CREDIT, 0)
    with pytest.raises(ConflictError):
        await allocate(tenant_id, a, 41)  # only 40 are unallocated

    await allocate(tenant_id, a, -5)
    assert (await money(tenant_id))[1] == 55 * CREDIT
    with pytest.raises(ConflictError):
        await allocate(tenant_id, a, -16)  # A has 15


async def test_an_assistant_spends_only_its_own_allocation() -> None:
    tenant_id, (a, b) = await funded_account(100, "A", "B")
    await allocate(tenant_id, a, 1)

    with pytest.raises(InsufficientCreditError):
        await hold(tenant_id, a, 2 * CREDIT)  # 99 unallocated credits do not count
    with pytest.raises(InsufficientCreditError):
        await hold(tenant_id, b, 1)  # never funded


async def test_parallel_requests_cannot_overspend() -> None:
    tenant_id, (a,) = await funded_account(10, "A")
    await allocate(tenant_id, a, 10)

    results = await asyncio.gather(
        *(hold(tenant_id, a, CREDIT) for _ in range(50)), return_exceptions=True
    )

    held = [r for r in results if isinstance(r, UUID)]
    assert len(held) == 10
    assert all(isinstance(r, UUID | InsufficientCreditError) for r in results)
    assert (await money(tenant_id))[2][a] == (10 * CREDIT, 10 * CREDIT)


async def test_settling_charges_the_real_cost_once() -> None:
    tenant_id, (a,) = await funded_account(10, "A")
    await allocate(tenant_id, a, 5)
    reservation = await hold(tenant_id, a, CREDIT)

    await settle(tenant_id, reservation, Usage(input=1000, output=100))
    await settle(tenant_id, reservation, Usage(input=1000, output=100))

    cost = 1000 * 2000 + 100 * 10000
    balance, allocated, wallets = await money(tenant_id)
    assert (balance, allocated) == (10 * CREDIT - cost, 5 * CREDIT - cost)
    assert wallets[a] == (5 * CREDIT - cost, 0)


async def test_a_released_hold_costs_nothing() -> None:
    tenant_id, (a,) = await funded_account(10, "A")
    await allocate(tenant_id, a, 5)

    await settle(tenant_id, await hold(tenant_id, a, CREDIT), None)

    assert await money(tenant_id) == (10 * CREDIT, 5 * CREDIT, {a: (5 * CREDIT, 0)})


async def test_a_hold_left_by_a_crash_is_charged_in_full() -> None:
    tenant_id, (a,) = await funded_account(10, "A")
    await allocate(tenant_id, a, 5)
    reservation = await hold(tenant_id, a, CREDIT)
    admin = get_settings().migration_database_url
    assert admin is not None
    engine = create_async_engine(admin.get_secret_value())
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "UPDATE credit_reservations SET created_at = now() - interval '1 hour' "
                "WHERE id = :id"
            ),
            {"id": reservation},
        )
    await engine.dispose()

    assert await ledger.expire_stale(get_session_factory()) >= 1

    assert (await money(tenant_id))[2][a] == (4 * CREDIT, 0)
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        row = await session.get(CreditReservation, reservation)
        assert row is not None and (row.status, row.actual_nanos) == ("expired", CREDIT)


async def test_the_daily_limit_covers_only_widget_calls() -> None:
    tenant_id, (a,) = await funded_account(10, "A")
    await allocate(tenant_id, a, 10)
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        await session.exec(  # type: ignore[call-overload]
            text(f"UPDATE assistant_credits SET widget_daily_limit_nanos = {2 * CREDIT}")
        )
        await session.commit()

    first = await hold(tenant_id, a, 2 * CREDIT, from_widget=True)
    with pytest.raises(InsufficientCreditError):
        await hold(tenant_id, a, 1, from_widget=True)
    await hold(tenant_id, a, CREDIT)  # an admin's own test still runs

    await settle(tenant_id, first, None)  # an unused hold frees the day's allowance
    await hold(tenant_id, a, CREDIT, from_widget=True)


async def test_the_books_balance_after_random_moves_and_calls() -> None:
    tenant_id, assistants = await funded_account(1000, "A", "B", "C")
    random.seed(7)
    spent, open_holds = 0, []

    for _ in range(150):
        assistant = random.choice(assistants)
        action = random.choice(("allocate", "hold", "settle"))
        try:
            if action == "allocate":
                await allocate(tenant_id, assistant, random.choice((-30, -5, 10, 60)))
            elif action == "hold":
                open_holds.append(await hold(tenant_id, assistant, random.randint(1, 20) * CREDIT))
            elif open_holds:
                usage = Usage(input=random.randint(0, 3000), output=random.randint(0, 300))
                await settle(tenant_id, open_holds.pop(), usage)
                spent += usage.input * PRICE.input + usage.output * PRICE.output
        except (ConflictError, InsufficientCreditError):
            pass

        balance, allocated, wallets = await money(tenant_id)
        assert balance == 1000 * CREDIT - spent
        assert allocated == sum(w for w, _ in wallets.values())
        assert balance - allocated >= 0
        assert all(0 <= held <= wallet for wallet, held in wallets.values())


async def test_deleting_an_assistant_returns_its_credit() -> None:
    tenant_id, (a,) = await funded_account(10, "A")
    await allocate(tenant_id, a, 8)

    # The app has no DELETE grant yet: there is no route that deletes an assistant.
    admin = get_settings().migration_database_url
    assert admin is not None
    engine = create_async_engine(admin.get_secret_value())
    async with engine.begin() as connection:
        await connection.execute(text("DELETE FROM assistants WHERE id = :id"), {"id": a})
    await engine.dispose()

    assert await money(tenant_id) == (10 * CREDIT, 0, {})


async def test_one_account_cannot_fund_or_charge_anothers_assistant() -> None:
    mine, _ = await funded_account(10, "Mine")
    theirs, (their_assistant,) = await funded_account(10, "Theirs")
    await allocate(theirs, their_assistant, 5)

    with pytest.raises(NotFoundError):
        await allocate(mine, their_assistant, 1)
    with pytest.raises(InsufficientCreditError):
        await hold(mine, their_assistant, 1)
    async with get_session_factory()() as session:
        set_tenant(session, mine)
        assert (await session.exec(select(CreditReservation))).all() == []


async def test_a_metered_call_is_held_priced_from_the_catalogue_and_settled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tenant_id, (a,) = await funded_account(10, "A")
    await allocate(tenant_id, a, 5)
    reply = AIMessage(
        content="hi",
        usage_metadata={"input_tokens": 1000, "output_tokens": 100, "total_tokens": 1100},
    )
    monkeypatch.setattr(
        factory, "chat_client", lambda *args, **kw: FakeMessagesListChatModel(responses=[reply])
    )
    chat = await factory.metered_chat(
        get_session_factory(),
        ledger.Payer(tenant_id, a),
        "claude-sonnet-5-6",
        purpose="answer",
        max_output=2048,
        effort="low",
    )

    await chat.invoke([HumanMessage("hello")])

    cost = 1000 * 2000 + 100 * 10000
    assert (await money(tenant_id))[2][a] == (5 * CREDIT - cost, 0)
