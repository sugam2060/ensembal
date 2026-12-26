"""Uploading an assistant's documents and seeing what became of them."""

from pathlib import PurePosixPath
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, UploadFile, status

from auth.dependencies import EditorAccess, ViewerAccess
from core.errors import InvalidInputError
from documents.dependencies import IngestionServiceDep
from documents.schemas import ChunkInfo, ChunkPage, DocumentSummary, Uploaded
from ingestion.limits import MAX_BYTES

router = APIRouter(
    prefix="/v1/tenants/{tenant_id}/assistants/{assistant_id}/documents", tags=["documents"]
)


def title_of(filename: str | None) -> str:
    """The file's own name, without any folders a client sent, and without NUL."""
    name = PurePosixPath((filename or "").replace("\\", "/")).name.replace("\x00", "").strip()
    if not name:
        raise InvalidInputError("the file needs a name")
    return name[:300]


@router.get("")
async def list_documents(
    access: ViewerAccess, service: IngestionServiceDep
) -> list[DocumentSummary]:
    rows = await service.overview(access.session, access.assistant_id)
    return [
        DocumentSummary.model_validate(
            {
                "id": document.id,
                "title": document.title,
                "version": version.number,
                "status": version.status,
                "error_code": version.error_code,
                "pages": version.page_count,
                "chunks": chunks,
                "updated_at": version.created_at,
            }
        )
        for document, version, chunks in rows
    ]


@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    file: UploadFile, access: EditorAccess, service: IngestionServiceDep
) -> Uploaded:
    data = await file.read(MAX_BYTES + 1)  # one over, so the limit can be seen to be passed
    done = await service.register(
        access.session, access.tenant_id, access.assistant_id, title_of(file.filename), data
    )
    return Uploaded(version=done.number, queued=done.queued)


@router.post("/{document_id}/versions", status_code=status.HTTP_202_ACCEPTED)
async def replace_document(
    document_id: UUID, file: UploadFile, access: EditorAccess, service: IngestionServiceDep
) -> Uploaded:
    """A newer file for this document. Its name does not matter: the title stays."""
    data = await file.read(MAX_BYTES + 1)
    done = await service.replace(
        access.session, access.tenant_id, access.assistant_id, document_id, data
    )
    return Uploaded(version=done.number, queued=done.queued)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: UUID, access: EditorAccess, service: IngestionServiceDep
) -> None:
    """Removes its text, vectors and files. It cannot be undone."""
    await service.delete(access.session, access.tenant_id, access.assistant_id, document_id)


@router.get("/{document_id}/chunks")
async def list_chunks(
    document_id: UUID,
    access: ViewerAccess,
    service: IngestionServiceDep,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> ChunkPage:
    total, chunks = await service.chunks(
        access.session, access.assistant_id, document_id, offset, limit
    )
    return ChunkPage(
        total=total,
        items=[ChunkInfo.model_validate(chunk, from_attributes=True) for chunk in chunks],
    )
