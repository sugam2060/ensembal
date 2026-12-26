---
name: new-module
description: Use when adding a feature folder, endpoint, service or repository under apps/api/src.
---

# Adding to a backend module

`apps/api/src/health/` is the worked example. Copy its shape.

1. Create only the files the module needs: `router.py`, `service.py`, `repository.py`, `schemas.py`, `dependencies.py`. Tables live in `database/schema/`, not in the module.
2. `router.py` parses input, calls one service method, returns a typed result. No queries or business rules.
3. `service.py` imports nothing from FastAPI, so the worker and CLI can call it.
4. `dependencies.py` builds the service and exposes an `Annotated[..., Depends(...)]` alias.
5. Register the router in `app_module.py`. That is the only file outside the module that changes.
6. Write the test first, in `apps/api/tests/`.

`ingestion/`, `retrieval/` and `evals/` get no router or `Depends`. Expose them over HTTP from another module.

Done when ruff, mypy and pytest all pass.
