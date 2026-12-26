"""FastAPI wiring. Kept apart so non-web code can import db_engine without FastAPI."""

from typing import Annotated

from fastapi import Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from database.db_engine import get_session

SessionDep = Annotated[AsyncSession, Depends(get_session)]
