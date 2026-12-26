"""Checks that need no database. RLS behaviour itself still needs a real Postgres."""

import io
import re
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, event, text
from sqlmodel import Session, SQLModel

from database.schema import CreditAccount

API = Path(__file__).parent.parent
TABLES = SQLModel.metadata.tables


def alembic_config(output: io.StringIO | None = None) -> Config:
    return Config(API / "alembic.ini", output_buffer=output)


def upgrade_sql() -> str:
    output = io.StringIO()
    command.upgrade(alembic_config(output), "head", sql=True)
    return output.getvalue()


def test_every_tenant_table_gets_forced_rls() -> None:
    security = ScriptDirectory.from_config(alembic_config()).get_revision("0003")

    assert security is not None
    expected = {name for name, table in TABLES.items() if "tenant_id" in table.columns}
    assert set(security.module.TENANT_TABLES) == expected


def test_migrations_create_exactly_the_declared_tables() -> None:
    created = set(re.findall(r"CREATE (?:UNLOGGED )?TABLE (\w+) \(", upgrade_sql()))

    assert created - {"alembic_version"} == set(TABLES)


def test_links_between_tenant_tables_include_the_tenant() -> None:
    for table in TABLES.values():
        for key in table.foreign_key_constraints:
            if "tenant_id" in key.referred_table.columns:
                assert "tenant_id" in key.column_keys, f"{table.name}: {key.name}"


def test_orm_account_insert_stays_within_the_column_grant() -> None:
    """app_rw may not insert a balance, so the ORM must not send one."""
    statements: list[str] = []
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE credit_accounts (tenant_id TEXT, balance_nanos INT, "
                "reserved_nanos INT, widget_daily_limit_nanos INT, widget_day TEXT, "
                "widget_day_nanos INT)"
            )
        )
    event.listen(engine, "before_cursor_execute", lambda c, cur, sql, *a: statements.append(sql))

    with Session(engine) as session:
        session.add(CreditAccount(tenant_id=uuid4()))
        session.commit()

    assert statements[0].startswith(
        "INSERT INTO credit_accounts (tenant_id, widget_daily_limit_nanos) VALUES"
    )
