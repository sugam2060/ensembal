# 0022: Why cases failed, and a suggested fix

## Context

A failed case showed scores and no reason, so a person had to work out the cause. People
using the product do not want to spend their time on that.

## Choice

- **A cause on every failed case, from plain code** (`evals/diagnosis.py`), free: the
  passage was missed, it refused or should have, the answer was wrong or unsupported, or it
  could not run. A case that could not run says why from the error's type only.
- **One AI analysis per finished run with failures**, made automatically: a sentence per
  case and one change for all of them, to the instructions or retrieval settings.
- **A person applies it.** That changes the draft and tries the failed cases again as
  trials (decision 0021). The gate is unchanged: publishing needs a new full run.
- Instructions holding a test question or expected answer are dropped. Retrieval runs are
  only ever offered settings. A suggestion written against other settings is not applied.

## Rejected

- Tuning by itself in a loop: more credit, and instructions fitted to the test questions
  would pass the gate without helping visitors.
- A suggestion per case: instructions are shared, so the changes would conflict.

## Limits

- The analysis reads document and visitor-style text, so its suggestion is untrusted until
  a person has read it.
- The guard finds copied questions and answers, not reworded ones.
- A change can break a case that passed. Only the next full run shows it.
- Runs finished before this have causes, and an analysis only when asked for.
- The quality of real suggestions has not been tried with a live model.
