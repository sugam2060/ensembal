# ruff: noqa: F811  (pytest fixtures are imported, then named as arguments)
"""The loader, the chat page and how they look."""

import json
import re
from base64 import b64encode
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest
from httpx import Response
from sqlmodel import col, update
from tests.integration.api_helpers import World
from tests.integration.test_evals import model, world  # noqa: F401
from tests.integration.test_widget import SITE, easy_gate, live, streaming  # noqa: F401

from core.config import get_settings
from core.errors import StorageUnavailableError
from core.storage import LocalStorage
from database.db_engine import get_session_factory, set_tenant
from database.schema import Assistant

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("database", "model")]

TEMPLATE = (
    "<!doctype html>\r\n<style>\r\nbody { margin: 0 }\r\n</style>\r\n"
    '<script type="application/json" id="config">__CONFIG__</script>\r\n'
    "<script>\r\nstart()\r\n</script>\r\n"
)


@pytest.fixture(autouse=True)
def built(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A stand-in for `npm run build` in apps/widget, and local file storage."""
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "embed.html").write_bytes(TEMPLATE.encode())
    (dist / "loader.js").write_text("load()", encoding="utf-8")
    monkeypatch.setattr(get_settings(), "widget_dist_dir", dist)
    monkeypatch.setattr(get_settings(), "storage_dir", tmp_path / "files")
    monkeypatch.setattr(get_settings(), "r2_bucket", None)
    return tmp_path / "files"


def config_of(page: Response) -> Any:
    assert page.status_code == 200, page.text
    found = re.search(r'id="config">(.*?)</script>', page.text, re.DOTALL)
    assert found
    return json.loads(found[1])


def allowed(content: str) -> str:
    return f"'sha256-{b64encode(sha256(content.encode()).digest()).decode()}'"


async def change(world: World, **values: Any) -> None:
    async with get_session_factory()() as db:
        set_tenant(db, world.tenant_id)
        await db.exec(update(Assistant).where(col(Assistant.id) == world.first).values(**values))
        await db.commit()


def stored(files: Path) -> list[Path]:
    return sorted(files.rglob("*.html"))


async def test_the_chat_page_allows_only_its_own_script_and_the_listed_websites(
    world: World,
) -> None:
    key = await live(world)

    page = await world.client.get(f"/embed/{key}")

    policy = page.headers["content-security-policy"]
    assert f"script-src {allowed(chr(10) + 'start()' + chr(10))}" in policy
    assert f"style-src {allowed(chr(10) + 'body { margin: 0 }' + chr(10))}" in policy
    assert "default-src 'none'" in policy and "connect-src 'self'" in policy
    assert f"frame-ancestors {SITE}" in policy
    assert page.headers["referrer-policy"] == "no-referrer"
    assert "\r" not in page.text  # or the browser's hash would not match ours


async def test_how_the_assistant_looks_is_filled_in_and_cannot_break_out(world: World) -> None:
    key = await live(world)
    greeting = "</script><script>steal()</script>"
    await change(
        world,
        greeting=greeting,
        theme={"primary_color": "#0f766e", "mode": "dark", "suggestions": ["Refunds?"]},
    )

    page = await world.client.get(f"/embed/{key}")

    config = config_of(page)
    assert config["greeting"] == greeting and "<script>steal" not in page.text
    assert (config["color"], config["mode"], config["corners"]) == ("#0f766e", "dark", "round")
    assert config["suggestions"] == ["Refunds?"] and config["origins"] == [SITE]
    assert config["title"]  # the assistant's name unless another is set


async def test_the_page_is_kept_in_storage_from_publishing_and_replaced_on_change(
    world: World, built: Path
) -> None:
    key = await live(world)
    assert len(stored(built)) == 1  # written when it was published

    first = await world.client.get(f"/embed/{key}")
    await change(world, greeting="Welcome back")
    second = await world.client.get(f"/embed/{key}")

    assert config_of(second)["greeting"] == "Welcome back" != config_of(first)["greeting"]
    assert len(stored(built)) == 1
    assert stored(built)[0].read_text(encoding="utf-8") == second.text


async def test_the_page_is_served_when_storage_is_down(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(*args: Any) -> None:
        raise StorageUnavailableError("down")

    for name in ("get", "put", "delete_folder"):
        monkeypatch.setattr(LocalStorage, name, down)
    key = await live(world)  # publishing does not depend on it either

    assert config_of(await world.client.get(f"/embed/{key}"))


async def test_the_loader_learns_the_look_only_on_a_listed_website(world: World) -> None:
    key = await live(world)
    url = f"/v1/widget/{key}/appearance"

    response = await world.client.get(url, headers={"origin": SITE})
    other = await world.client.get(url, headers={"origin": "https://evil.example"})

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == SITE
    assert response.json() == {
        "color": "#5e6ad2",
        "position": "right",
        "mode": "auto",
        "corners": "round",
        "title": response.json()["title"],
    }
    assert other.status_code == 403
    assert "access-control-allow-origin" not in other.headers


async def test_the_loader_is_served_to_any_website(world: World, built: Path) -> None:
    response = await world.client.get("/loader.js")

    assert response.text == "load()"
    assert response.headers["content-type"].startswith("text/javascript")
    assert response.headers["cross-origin-resource-policy"] == "cross-origin"


async def test_a_widget_that_was_not_built_says_so(
    world: World, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    key = await live(world)
    monkeypatch.setattr(get_settings(), "widget_dist_dir", tmp_path / "missing")

    assert (await world.client.get("/loader.js")).status_code == 503
    assert (await world.client.get(f"/embed/{key}")).status_code == 503
