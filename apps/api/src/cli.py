"""Operator and developer commands: `uv run python src/cli.py --help`."""

import argparse
import asyncio
import sys
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID

from langchain_core.messages import HumanMessage

from billing import ledger
from billing.operator import grant
from billing.service import CreditService
from core.config import get_settings
from core.errors import AppError
from core.storage import LocalStorage, get_storage
from core.tracing import flush_traces
from database.db_engine import dispose_engine, get_session_factory, set_tenant
from ingestion.copying import copy_files
from ingestion.service import IngestionService
from llm.factory import metered_chat
from llm.metered import drain
from retrieval.service import RetrievalService
from search.service import SearchService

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

    take = command("ingest", "add a PDF to an assistant; the worker parses it")
    take.add_argument("assistant", type=UUID)
    take.add_argument("file", type=Path)

    listing = command("documents", "show an assistant's documents and their state")
    listing.add_argument("assistant", type=UUID)

    find = command("search", "find the passages an assistant would answer from")
    find.add_argument("assistant", type=UUID)
    find.add_argument("question")
    find.add_argument("--top-k", type=int, choices=range(1, 101), metavar="1-100")
    find.add_argument("--top-n", type=int, choices=range(1, 21), metavar="1-20")

    command("copy-to-bucket", "copy the account's local files into the R2 bucket")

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


def ingestion() -> IngestionService:
    return IngestionService(get_storage(get_settings()), CreditService())


async def ingest(tenant_id: UUID, assistant_id: UUID, file: Path) -> None:
    try:
        data = await asyncio.to_thread(file.read_bytes)
    except OSError as error:
        raise SystemExit(f"cannot read {file}: {error.strerror}") from error
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        done = await ingestion().register(session, tenant_id, assistant_id, file.name, data)
    state = "queued for parsing" if done.queued else "unchanged, nothing to do"
    print(f"{file.name} version {done.number}: {state}")


async def show_documents(tenant_id: UUID, assistant_id: UUID) -> None:
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        for row in await ingestion().list_for(session, assistant_id):
            # the columns of repository.versions_of
            error = f" ({row.error_code})" if row.error_code else ""
            print(f"{row.title} v{row.number}: {row.status}, {row.page_count} pages{error}")


async def search(args: argparse.Namespace) -> None:
    service = SearchService(RetrievalService(get_session_factory()))
    found = await service.search(
        args.account, args.assistant, args.question, top_k=args.top_k, top_n=args.top_n
    )
    for number, passage in enumerate(found.passages, start=1):
        print(
            f"\n[{number}] {passage.title}, page {passage.page}  score {passage.score:.3f}  "
            f"meaning #{passage.vector_rank or '-'}  words #{passage.keyword_rank or '-'}"
        )
        print(passage.content)
    if not found.passages:
        print("nothing found")
    print(f"\ncost {found.cost_nanos / service.credit_nanos():.4f} credits")


async def copy_to_bucket(tenant_id: UUID) -> None:
    settings = get_settings()
    if not settings.r2_bucket:
        raise SystemExit("set the R2_ settings first: files would be copied onto themselves")
    done = await copy_files(
        get_session_factory(),
        tenant_id,
        LocalStorage(settings.storage_dir),
        get_storage(settings),
        settings.storage_prefix,
    )
    for item in done:
        print(f"{item.title} v{item.number}: {item.outcome}")
    if not done:
        print("no documents")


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
    elif args.command == "ingest":
        await ingest(args.account, args.assistant, args.file)
    elif args.command == "documents":
        await show_documents(args.account, args.assistant)
    elif args.command == "search":
        await search(args)
    elif args.command == "copy-to-bucket":
        await copy_to_bucket(args.account)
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
