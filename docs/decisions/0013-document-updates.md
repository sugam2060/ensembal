# 0013: Updating a document

## Context

Manuals change a few pages at a time. Parsing is charged by the page (1.25 credits) and is by
far the largest cost of taking a document in, and the replaced text must stop being searched.

## Choice

- A new version of a document is made by uploading a file with the same name, or by "Replace"
  on that document.
- Each page is fingerprinted from its rendered picture (form fields included, the top and
  bottom 6% left out) and all its text, less page numbers at the edges. Pages any earlier
  version had, at any position, reuse that version's parsed result.
  Only the others are sent to LlamaParse (`page_ranges.target_pages`) and charged.
- The page plan is saved as `parsed/pages.json` before the job is sent, so a retry reads the
  same pages and never pays twice. Another parser version means a full parse.
- Figure descriptions are kept by the hash of the picture and carried to the next version.
- Within a section, chunk boundaries also follow the paragraphs' own hashes, so an edit does
  not move every later boundary. Unchanged chunks copy their vectors.
- When a version becomes ready, the chunks of older versions are deleted in the same
  transaction, except those a frozen assistant version uses. Files and version rows stay.

## Why

Paying for what changed is what makes keeping documents current affordable. Keeping the chunks
of frozen versions means the live assistant answers from exactly what passed its evaluation.

## Rejected

- **Parsing the whole file again:** simpler, and 125 credits for a one-page edit of a 100-page
  manual.
- **Comparing page text only:** misses a changed diagram or scanned page.
- **Matching pages by position:** one inserted page would re-read all that follow.

## Limits

A re-export that changes layout or fonts, or a changed date inside every page's body, costs a
full parse. A picture changed only in the top or bottom strip is not noticed (its words are). A footer with
a bare page number beside other words reads as changed when pages shift. Heading levels on pages
parsed alone might differ. Checked once against the real service (2026-12-26): a 3-page
file cost 3.75 credits, and the same file with one page changed cost 1.25.

## Deleting a document

- The request marks the document deleted and removes the chunks of every version, frozen ones
  too (handoff 3.10), in one transaction. The rows stay as a record.
- It queues one worker job per version, which removes that version's folder and retries while
  the store is down. Jobs run one at a time, so a parse in flight finishes first and is then
  cleaned up. A job waiting to retry does not hold the others up (migration 0014).
- The worker asks again before every paid call, so deleting during processing stops further
  charges. A parse already sent is still billed.
- Editors can delete, as they can upload. The dashboard asks for confirmation.
