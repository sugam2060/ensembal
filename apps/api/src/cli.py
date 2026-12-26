"""Operator and developer commands: `uv run python src/cli.py --help`."""

import argparse
import asyncio
import sys
from collections.abc import Sequence
from uuid import UUID

from langchain_core.messages import HumanMessage

from billing import ledger
from billing.operator import grant
from billing.service import CreditService
from core.config import get_settings
from core.errors import AppError
from core.tracing import flush_traces
from database.db_engine import dispose_engine, get_session_factory, set_tenant
from llm.factory import metered_chat
from llm.metered import drain

ACTOR = "cli"  # who moved the credit, in the transfer log


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="cli", description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)

    def command(name: str, help_text: str) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=help_text)
        sub.add_argument("account", type=UUID, help="the id in the dashboard's address bar")
        return sub

    add = command("grant", "give an account credit (needs MIGRATION_DATABASE_URL)")
    add.add_argument("credits", type=int)
    add.add_argument("--note", default="granted from the command line")

    command("balance", "show an account's credit and its assistants' wallets")

    move = command("allocate", "move credit to an assistant; negative takes it back")
    move.add_argument("assistant", type=UUID)
    move.add_argument("credits", type=int)

    call = command("test-call", "one small real model call, paid by an assistant and traced")
    call.add_argument("assistant", type=UUID)
    call.add_argument("--model", help="a model id from the catalogue")
    return root


async def show_balance(tenant_id: UUID) -> None:
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        overview = await CreditService().overview(session, tenant_id)
    unit = overview.credit_nanos
    print(f"balance {overview.balance_nanos / unit:g} credits")
    print(f"unallocated {overview.unallocated_nanos / unit:g}")
    for wallet in overview.assistants:
        free = (wallet.balance_nanos - wallet.held_nanos) / unit
        print(f"  {wallet.assistant_id}  {wallet.name}: {free:g} available")


async def test_call(tenant_id: UUID, assistant_id: UUID, model: str) -> None:
    chat = await metered_chat(
        get_session_factory(),
        ledger.Payer(tenant_id, assistant_id),
        model,
        purpose="answer",
        max_output=2000,
        effort="low",
        trace_text=True,  # our own words, not a visitor's
    )
    reply = await chat.invoke([HumanMessage("Reply with the single word: ready")])
    print(reply.text)


async def run(argv: Sequence[str]) -> None:
    args = parser().parse_args(argv)
    settings = get_settings()
    if args.command == "grant":
        if args.credits <= 0 or settings.migration_database_url is None:
            raise SystemExit("credits must be positive and MIGRATION_DATABASE_URL set")
        url = settings.migration_database_url.get_secret_value()
        await grant(url, args.account, args.credits * settings.credit_nanos, args.note)
        print(f"granted {args.credits} credits")
    elif args.command == "balance":
        await show_balance(args.account)
    elif args.command == "allocate":
        async with get_session_factory()() as session:
            set_tenant(session, args.account)
            amount = args.credits * settings.credit_nanos
            await CreditService().allocate(session, args.account, args.assistant, amount, ACTOR)
        print(f"moved {args.credits} credits")
    else:
        await test_call(args.account, args.assistant, args.model or settings.answer_model)


async def main(argv: Sequence[str] | None = None) -> None:
    try:
        await run(sys.argv[1:] if argv is None else argv)
    finally:
        await drain()
        flush_traces()
        await dispose_engine()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (AppError, RuntimeError) as error:
        raise SystemExit(str(error)) from error
