# 0016: Evaluation runs

## Context

No version goes live until it passes an evaluation run (handoff 3.9). Retrieval and the
agent can fail separately, so each has its own test questions and runs.

## Choice

- **Two suites**, `rag` and `agent`, each with up to 50 cases per assistant.
- **RAGAS 0.4.4 scores, our runner decides.** Context precision and recall for retrieval;
  goal accuracy and faithfulness for the agent. Whether a quoted passage was found,
  whether it refused when it should, latency and cost are plain code.
- RAGAS calls our own model class (`llm/judge.py`), so every judge call is held and
  settled. Its replies are asked for as JSON: some Claude models reject a forced tool.
- **Our own generator.** Cases cover named kinds of edge case. A generated quote must be
  in the passage it names, or the case is dropped. A person approves before it counts.
- A run is a worker job. Each result is committed as it finishes; resuming runs only what
  is missing. A case that could not be run means no verdict, not a fail.
- Only agent runs have a gate, and the database's publish backstop now requires one.
- A run records the case ids, model, instructions, tuning and document versions. Quotes
  are not copied into it, and deleting a document removes them and retires their cases.

A case passes: retrieval, every quote found or context recall of at least 0.8 (the
same facts are often in two places, such as a summary table and a section); agent, refused exactly when expected, and if answered, judged correct with
faithfulness of at least 0.8.

## Rejected

- DeepEval: telemetry and test tooling in the production app.
- RAGAS's test generator: no fixed count, no edge-case kinds, no checked quote.
- Writing the judge prompts ourselves: fewer packages, but nothing to compare with.

## Costs and limits

- RAGAS adds about 30 packages, holds `jiter` at 0.18 and imports slowly, so only the
  worker loads it. Its telemetry is switched off in `llm/__init__.py`.
- The estimate shown before a run is a guess at token counts.
- A run gives no verdict if one of its questions or any document changes while it runs
  or before it is resumed.
- Deleting a document removes quotes, but questions, expected answers and past results
  made from it remain, as does the text of eval runs in Langfuse if `EVAL_TRACE_TEXT` is on
  (it is off unless the operator sets it).
- Publishing is not built. When it is, it must also check that the draft has not changed
  since the run it relies on: the draft can be edited after a run.
- The judge is not yet checked against 50 hand labels.
