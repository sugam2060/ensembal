"""Keeps the reusable modules free of web and widget code."""

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).parent.parent / "src"
FORBIDDEN = {"fastapi", "starlette", "widget", "main", "app_module"}


def imported_roots(path: Path) -> set[str]:
    roots: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            roots.add(node.module.split(".")[0])
    return roots


@pytest.mark.parametrize("module", ["ingestion", "retrieval", "evals"])
def test_reusable_module_has_no_web_imports(module: str) -> None:
    for path in (SRC / module).rglob("*.py"):
        assert not imported_roots(path) & FORBIDDEN, path
