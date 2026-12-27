# 0024: A ReAct agent that cites nothing

Replaces the flow and the citations of [0015](0015-support-agent.md).

## Context

The graph searched once and then let the model answer. The assistant did not follow the
business's instructions well, visitors did not want sources, and the "not found" sentence
was fixed text no instruction could change.

## Choice

- A ReAct loop in the same LangGraph graph: the model calls `search_documents` when it needs
  to, up to three times, or `cannot_answer`.
- A guard: an answer (or refusal) given without any search is dropped unless the message
  is a greeting, thanks or goodbye, matched in code. The server then searches and asks
  again. Nothing is streamed until a search has happened.
- The separate rewrite call is gone: the model writes its own query from the conversation.
- The business's instructions come first, then fixed rules they cannot override.
- No citations. Passages are sent without names or numbers, stray `[1]` marks are
  removed, and `message_citations` is no longer written (the table stays).
- `cannot_answer` carries the reply shown to the visitor, cut to 600 characters. A fixed
  sentence is used only when there are no words.
- The test chat shows the business the passages looked up.
- The shortest word limit is 15.

## Why

Search as a tool is what was asked for; the guard keeps the one property the fixed flow
gave, that a fact is never answered from the model's own memory without looking.

## Rejected

- No guard: cheaper, but it can invent the business's facts.
- A forced first search (0015): greetings pay for it, and the model cannot choose.
- A fixed refusal sentence: predictable, but ignores the business's tone and language.

## Known cost

- A question of fact now takes two model calls, so it is slower and dearer.
- A greeting in a language the list does not know is searched for first.
- "Never mention documents" and the word limit are instructions, not guarantees.
- A visitor can no longer check a source. Faithfulness in the evals is the check left.
