# 0015: The support agent

## Context

Retrieval finds passages. The assistant has to answer from them, cite them, and say
when it cannot. Evaluation runs need that to be measurable.

## Choice

A LangGraph graph: rewrite the question (only with history), search, then the model,
which may search twice more, call `cannot_answer`, or answer.

- The graph runs the first search itself, so an answer cannot skip the documents.
- No tool is forced: some Claude models reject forced tool choice.
- Passages are numbered as they are found. The server removes any citation of a
  number that was not retrieved.
- With nothing to search, it refuses without calling a model.
- Passages and questions sit in delimited blocks with `<` escaped, and the only tools
  search or refuse, so text in a document cannot make the agent change anything.
- Every call uses the draft's model and is held and settled (`rewrite`, `answer`).
- History comes from the caller. Test chat keeps it in the browser and stores nothing.

## Why

The spec's fixed flow keeps refusals measurable. Letting the model search again helps
with two-part questions, at a bounded cost: at most four answer calls.

## Rejected

- `create_agent` with middleware: the first search would be the model's choice.
- A LangGraph checkpointer: conversations belong in our tables, under row-level
  security and retention.

## Known cost

A balance that covers a search but not the answer's hold pays for the search and then
is refused. The loss is that of one search each time.

## Not yet

Token streaming and saved conversations (with the widget). Figure images are not sent
to the model; it reads their descriptions.
