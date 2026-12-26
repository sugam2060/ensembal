"""Column helpers shared by the tables.

Columns with a database default are declared `| None = None`: the ORM then leaves
them out of the INSERT and Postgres fills them in.
"""

from typing import Any
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKeyConstraint, Text, func, text
from sqlmodel import Field, SQLModel

SQLModel.metadata.naming_convention = {
    "pk": "%(table_name)s_pkey",
    "uq": "%(table_name)s_%(column_0_N_name)s_key",
    "fk": "%(table_name)s_%(column_0_N_name)s_fkey",
    "ck": "%(table_name)s_%(constraint_name)s_check",
    "ix": "%(table_name)s_%(column_0_N_name)s_idx",
}

TIMESTAMPTZ: Any = DateTime(timezone=True)


def uuid_pk() -> Any:
    return Field(
        default_factory=uuid4,
        primary_key=True,
        sa_column_kwargs={"server_default": text("gen_random_uuid()")},
    )


def tenant_fk(**kwargs: Any) -> Any:
    """tenant_id that points at the tenant itself."""
    return Field(foreign_key="tenants.id", ondelete="CASCADE", **kwargs)


def text_field(**kwargs: Any) -> Any:
    return Field(sa_type=Text, **kwargs)


def db_default(sql: str, sa_type: Any) -> Any:
    return Field(
        default=None,
        nullable=False,
        sa_type=sa_type,
        sa_column_kwargs={"server_default": text(sql)},
    )


def now_on_insert() -> Any:
    return Field(
        default=None,
        nullable=False,
        sa_type=TIMESTAMPTZ,
        sa_column_kwargs={"server_default": func.now()},
    )


def timestamp() -> Any:
    return Field(default=None, sa_type=TIMESTAMPTZ)


def parent_fk(column: str, table: str, *, ondelete: str | None = "CASCADE") -> ForeignKeyConstraint:
    """Composite (tenant_id, parent_id) key: FK checks ignore RLS, this stops cross-tenant links."""
    return ForeignKeyConstraint(
        ["tenant_id", column], [f"{table}.tenant_id", f"{table}.id"], ondelete=ondelete
    )
