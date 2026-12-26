# 0010 PDF parsing

## Context

Uploads are PDFs with text, scans, tables and figures.

## Choice

- LlamaParse, agentic tier, with a pinned version and its result cache off.
- The worker parses one file at a time. The result is `parsed.json` (headings, text, tables, figures with page numbers) and the figure crops.
- A parse is a paid call: the pages are counted first, held at $0.0125 each, and settled when the job completes. A failed job costs the assistant nothing. A timeout keeps the hold.
- A file with the same name is a new version of that document. The same bytes again do nothing.

## Why

One API covers OCR, tables and figures without heavy local models. The page count is known before anything is sent, so the hold is exact.

## Rejected

- Docling on our machine: too much compute (the user's call).
- Mistral OCR and Azure Document Intelligence: the user chose LlamaParse.
- Claude reading the PDF: no figure crops.

## Limits

- Customers' files leave our servers.
- The 10,000 free credits a month (about 1,000 pages) lower our bill, not the price to the assistant.
- A retry collects the job already sent. A worker that dies between sending the file and saving the job id sends it twice.
- A file that stops the worker three times is marked failed.
- At most 200 figures and 100 MB of them are kept; others are left out.
- Every page of a changed file is parsed and paid again.
- Files are on local disk. Deleting a document's files comes with the delete feature.
