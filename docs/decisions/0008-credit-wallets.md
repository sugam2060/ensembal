# 0008 Credit wallets per assistant

## Context

Organizations get credit and decide how much each assistant may spend. No credit, no AI. The spec planned one balance per account.

## Choice

- The account holds `balance` and `allocated`; each assistant has a wallet. An assistant spends only its wallet. `balance - allocated` is unallocated.
- Money is integer nano-USD. One credit is $0.01 (`CREDIT_NANOS`), with an optional markup (`CREDIT_MARKUP_PERCENT`).
- Before a call, the worst case is held with one `UPDATE` whose `WHERE` checks the free amount. After it, the reported usage is charged at the rates stored with the hold.
- The worst case counts request bytes as tokens, so it is never below the real cost.
- Only `src/llm/` may import a provider library; a test enforces it.
- A hold is released only when the call cannot have been billed: a 4xx, or no connection. Otherwise the worker charges it in full after 15 minutes.
- No SDK retries: one hold pays for one attempt. Retrying, if added, takes a new hold.
- Shutdown waits for running calls to settle.
- The operator grants credit (`src/cli.py grant`) under the `app_operator` role, the only one that can record a purchase. The app role can still update a balance, which settlement needs.
- The daily widget limit is per assistant.

## Why

A wallet row per assistant gives a hard cap and a single row to lock. The alternative, a spending limit checked against a sum of past calls, can be passed by parallel requests.

## Rejected

- A shared account balance with soft limits: one assistant could use up another's budget.
- Estimating tokens with a tokenizer for the hold: two providers, two tokenizers, and it can be low.
- Online payment: not in version 1.

## Limits

- A call needs more free credit than it usually costs.
- Cache writes are priced at the short-lived rate; we never ask for the longer one.
- Ingestion and eval runs (later parts) still need an up-front estimate.
- Nothing sets the daily widget limit yet; the widget comes in Phase 3.
