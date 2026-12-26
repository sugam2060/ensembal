# The models on offer are rows in one global table

**Context:** an admin picks a model for each assistant and sees what it costs. The credit ledger will need the same prices. The user asked for Anthropic and OpenAI models, which replaces "multiple model providers" in the spec's "Not in version 1".

**Choice:** `ai_models`, keyed by the provider's model id, four per provider from cheapest to most capable. No `tenant_id` and no RLS: every account reads the same list at `GET /v1/models`. The app roles can only `SELECT`; models and prices change through migrations. Prices are integer nano-USD per token. `assistant_versions.model` is a foreign key to it.

**Why:** a price is money, so it changes in review, with history. The foreign key stops a version naming a model we cannot price. The id goes unchanged to `ChatAnthropic` or `ChatOpenAI`.

**Rejected:** a list in code (the database could not check versions against it), a setting per environment, and an admin screen for prices (nobody but the operator should edit them).

**Cost and limits:**
- Retire a model with `is_active = false`; never delete it, old versions point at it.
- The table holds current prices only. A reservation must record what it actually charged.
- Cached-input, cache-write and batch prices are not stored yet. The credit wrapper needs the cache prices before it uses prompt caching.
- No model call is made yet. Phase 1 needs the OpenAI integration and key, and must check each model's parameters: they differ between the two providers and between models.
