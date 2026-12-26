"""Public routes. The key in the path grants nothing: a listed website gets a session
token, and only the token allows a chat."""

from typing import Annotated

from fastapi import APIRouter, Header, Response, status
from fastapi.responses import HTMLResponse, StreamingResponse

from widget import page, stream
from widget.dependencies import ClientIp, VisitorDep, WidgetServiceDep
from widget.schemas import Appearance, ChatIn, SessionInfo, TicketIn, Transcript

router = APIRouter(tags=["widget"])

ResumeKey = Annotated[str | None, Header(alias="x-conversation-key", max_length=100)]
Origin = Annotated[str, Header(max_length=300)]


def _cors(response: Response, origin: str, allowed: list[str]) -> None:
    """Only this route is called from another website, so only it answers to one."""
    response.headers["Vary"] = "Origin"
    if origin in allowed:
        response.headers["Access-Control-Allow-Origin"] = origin


@router.get("/v1/widget/{key}/appearance")
async def appearance(
    key: str, service: WidgetServiceDep, response: Response, origin: Origin = ""
) -> Appearance:
    """For the loader's button. A website that is not listed learns nothing."""
    site = await service.site(key)
    look = await service.appearance(site, origin)
    _cors(response, origin, site.origins)
    response.headers["Cache-Control"] = "no-cache"
    return look


@router.options("/v1/widget/{key}/sessions", status_code=status.HTTP_204_NO_CONTENT)
async def session_preflight(
    key: str, service: WidgetServiceDep, response: Response, origin: Origin = ""
) -> None:
    _cors(response, origin, (await service.site(key)).origins)
    response.headers["Access-Control-Allow-Methods"] = "POST"
    response.headers["Access-Control-Max-Age"] = "600"


@router.post("/v1/widget/{key}/sessions")
async def create_session(
    key: str,
    service: WidgetServiceDep,
    ip: ClientIp,
    response: Response,
    origin: Origin = "",
) -> SessionInfo:
    site = await service.site(key)
    info = await service.create_session(site, origin, ip)
    _cors(response, origin, site.origins)
    response.headers["Cache-Control"] = "no-store"
    return info


@router.post("/v1/widget/{key}/chat")
async def chat(
    data: ChatIn,
    visitor: VisitorDep,
    service: WidgetServiceDep,
    ip: ClientIp,
    resume_key: ResumeKey = None,
) -> StreamingResponse:
    reply = await service.start_reply(visitor, data.message_id, data.message, resume_key, ip)
    return StreamingResponse(
        stream.frames(reply.events),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-store",
            "X-Accel-Buffering": "no",  # or a proxy holds the reply until it ends
            "X-Conversation-Key": reply.conversation_key,
        },
    )


@router.get("/v1/widget/{key}/conversation")
async def conversation(
    visitor: VisitorDep, service: WidgetServiceDep, resume_key: ResumeKey = None
) -> Transcript:
    return await service.transcript(visitor, resume_key)


@router.post("/v1/widget/{key}/tickets", status_code=status.HTTP_201_CREATED)
async def open_ticket(
    data: TicketIn,
    visitor: VisitorDep,
    service: WidgetServiceDep,
    ip: ClientIp,
    resume_key: ResumeKey = None,
) -> None:
    await service.open_ticket(visitor, data, resume_key, ip)


@router.get("/embed/{key}", response_class=HTMLResponse)
async def embed(key: str, service: WidgetServiceDep) -> HTMLResponse:
    """The page inside the iframe. Only the listed websites may frame it."""
    site = await service.site(key)
    html = await service.embed_page(site)
    return HTMLResponse(
        html,
        headers={
            "Content-Security-Policy": page.content_policy(html, site.origins),
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.get("/loader.js")
async def loader() -> Response:
    """The script in the business's script tag. The same for everyone."""
    return Response(
        await page.built("loader.js"),
        media_type="text/javascript",
        headers={
            "Cache-Control": "public, max-age=300",
            "Cross-Origin-Resource-Policy": "cross-origin",
            "X-Content-Type-Options": "nosniff",
        },
    )
