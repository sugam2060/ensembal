# 0023: Publishing warns instead of refusing

Replaces the gate of decision 0017.

## Context

A business could not put its assistant on its site until both suites had 20+ approved
cases and passed at 90%. The owner of the product decided that this asks too much of the
people using it.

## Choice

- **The draft may be published once each suite, retrieval and agent, has a finished run on
  it.** A run that stopped, or has a case that could not run, is not finished.
- **Everything else is a warning:** too few cases, a low pass rate, failed must-pass cases,
  a drop against the live version, and questions, settings or documents changed since the
  run. The publisher confirms them before it goes live.
- The backend still enforces what is required, and the database trigger requires a
  completed run of each suite (migration 0020).
- A run still records whether it met the targets (`gate_passed`); nothing refuses on it.

## Rejected

- Requiring the run to match the draft as it is now: the owner asked only that evals be run.
- Removing the targets: the warnings need them.

## Limits

- An assistant that gives wrong answers can go live. Nothing but the person stops it.
- A run of one case per suite satisfies the requirement, and it may be of older settings or
  documents.
