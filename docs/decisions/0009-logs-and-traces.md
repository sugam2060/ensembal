# 0009 Logs and traces

## Context

We need to see what the system does without keeping what people wrote.

## Choice

- Logs are one JSON object per line with a request id (`X-Request-ID`, taken from the caller if well formed). The access line names the route's template, never the path. Errors are logged by type and place, never by message.
- Langfuse Cloud, one generation per metered call, written by `src/llm/`: model, tokens, cost, account, assistant, reservation and request ids.
- Text is sent only for test and eval calls (`trace_text`). A widget call never sends it, whatever the caller asks.
- Without `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY`, nothing is traced.

## Why

Every paid call already goes through one class, so tracing it there covers all of them and keeps the content rule in one place.

## Rejected

- Langfuse's LangChain callback: it records prompts and replies by default.
- Self-hosted Langfuse: needs Redis and ClickHouse.
- Error messages in logs: a provider or a validator can repeat the input.

## Limits

- The agent (part 1.5) will need a parent trace to group one question's calls.
- Worker jobs have no request id.
