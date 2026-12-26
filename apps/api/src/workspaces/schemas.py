from uuid import UUID

from pydantic import BaseModel


class WorkspaceSummary(BaseModel):
    id: UUID
    name: str
    can_edit: bool
