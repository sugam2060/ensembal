"""Granting credit, as app_operator. Only that role can record a purchase.

The app role can still change a balance, because settling needs to. No route does so otherwise.
"""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


async def grant(superuser_url: str, tenant_id: UUID, amount_nanos: int, note: str) -> None:
    engine = create_async_engine(superuser_url, hide_parameters=True)
    try:
        async with engine.begin() as connection:
            await connection.execute(text("SET LOCAL ROLE app_operator"))
            await connection.execute(
                text("SELECT set_config('app.tenant_id', :id, true)"), {"id": str(tenant_id)}
            )
            updated = await connection.execute(
                text(
                    "UPDATE credit_accounts SET balance_nanos = balance_nanos + :amount "
                    "WHERE tenant_id = :id"
                ),
                {"id": tenant_id, "amount": amount_nanos},
            )
            if updated.rowcount != 1:
                raise ValueError("no such account")
            await connection.execute(
                text(
                    "INSERT INTO credit_purchases (tenant_id, amount_nanos, note) "
                    "VALUES (:id, :amount, :note)"
                ),
                {"id": tenant_id, "amount": amount_nanos, "note": note},
            )
    finally:
        await engine.dispose()
