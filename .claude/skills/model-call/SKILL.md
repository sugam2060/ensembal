---
name: model-call
description: Use when adding or changing any LLM or embedding call, prompt, LangGraph node, eval judge or test-question generator.
---

# Calling a model

Spec: handoff sections 3.5–3.9.

- Load the `claude-api` skill for model IDs, parameters and prices. Do not rely on memory.
- Ask for the monthly budget before the first live call. Tests use a fake model.
- Order: hold the worst-case cost and commit, call the model with no transaction open, settle the real cost in a new transaction. This applies to embeddings too.
- A visitor disconnecting does not cancel the charge: finish in the background.
- Put document text and visitor messages in clearly delimited data blocks, never in the system instructions.
- Citations are checked on the server against the retrieved chunks.
- Nothing but `text`, `citation`, `cannot_answer`, `error`, `done` reaches the widget.
- Do not log prompts or responses.

A change to a prompt, model or retrieval setting can change answer quality: run the evals once they exist, and report the numbers.
