# 0017: Publishing

## Context

Nothing could go live: no code froze a version or moved `published_version_id`.

## Choice

- **The draft may be published** when the latest completed run of *both* suites, on that
  draft, has 20+ approved cases, every must-pass case passing and at least 90% overall.
- **A run stops counting** when the approved questions, instructions, model, tuning,
  documents or gate settings differ from what it used.
- **Publishing** links the document versions, freezes the draft, opens the next draft and
  moves the pointer, in one transaction. It locks the documents, then the assistant: the
  order deleting a document takes them in.
- **Published versions search their frozen documents.** A replaced document stays as it
  was until the next publish; a deleted one is gone at once, published or not.
- **No more than 5 points below the published version, on the questions both were asked
  and that have not been edited.** Comparing only identical test sets would have needed
  the published version re-run (and paid for) after any new question.
- **A run searches only the documents it recorded,** so one added and removed while it runs
  cannot help it pass. Runs cannot be started or resumed on a version once it is published.
- **Turning off keeps the bar:** the newest published version is still compared against.
- A retired model cannot be published or restored.
- **Restore and turn off** need no new run. A restored version passed when published.
- The database trigger refuses a pointer to a version without a passing run of each suite.

## Rejected

- Requiring 100% minus 5 points when the test set changed (the earlier behaviour): adding
  one question would have raised the bar to 95%.
- Publishing the draft and editing the frozen row afterwards: versions are immutable.

## Limits

- Appearance (greeting, colour, position) is not versioned and needs no run.
- The judge is still not checked against hand labels, so the gate is only as good as it.
