# 0021: Running one case again

## Context

A run could only be resumed or started again as a whole. After a fail, the usual next step
is to change the instructions and ask that one question again. But a run is a verdict on
one configuration, and the publish gate reads it.

## Choice

- **A failed or unrun case can be run again, one at a time per suite.**
- **It counts only when it fills a case that never ran** (no result, or it errored), and
  nothing has changed: same draft, model, instructions, tuning, documents and case. This is
  finishing the run one case at a time. The last one to fill gives the run its verdict.
- **Everything else is a trial** with the draft as it is now. It is kept in `eval_reruns`,
  shown beside the original, and nothing the gate reads changes. Publishing needs a new
  full run, as before.
- The server decides which it is. The caller cannot ask for a trial to count.
- Both go through the worker, on the run's lock, and every model call is held and settled.
- Only the latest attempt per case is kept, with what all attempts cost.

## Rejected

- Counting a retry of a failed case when nothing changed: a model's answers vary, so
  retrying until it passes would raise the pass rate without improving the assistant.
- Keeping the newest result of each case across settings: a new instruction can break cases
  that passed before, and they would never be asked again.

## Limits

- Instructions do not affect retrieval, so a retrieval trial only differs after the
  retrieval settings, documents or the question change.
- A trial's answer stays after its documents are deleted, like other past results.
- A trial's credit shows beside the trial, not in the run's total.
