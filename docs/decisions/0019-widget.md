# 0019: The widget and how its page is served

## Context

The chat has to run on other people's websites without either side breaking or reading the
other, look like the business's own, and be stored in R2 and served by our API.

## Choice

- **A small loader plus an iframe.** The loader (about 2 KB gzipped) draws a button in a
  closed shadow root. Everything else is on our origin, so the website cannot read the chat.
- **The page is one document**: script and style inline, allowed by their hashes in the
  content policy. Only the listed websites may frame it.
- **How it looks is filled in as JSON data**, with `<` escaped. Appearance is not versioned:
  a change shows on the next visit.
- **The page is stored under a hash of its content**, written when the assistant is
  published and again on the first visit after a change or a new build. It is written after
  the publish commits, not before: any request can make it, so there is no gap to close,
  and no transaction waits on storage. With storage down it is served anyway.
- **Answers are Markdown built as DOM nodes**: no HTML, no images, only `https` and
  `mailto` links.
- **The loader asks only for the look** on page load (listed websites only). A session is
  made when the chat is opened, so a page view costs no row and no rate limit.

## Rejected

- A framework: a chat window is a few hundred lines.
- One page per version with a fixed name: a new build would keep serving the old script.
- External fonts: another request from the visitor's browser to someone else.

## Limits

- A website with its own content policy must allow our origin in `script-src`, `connect-src`
  and `frame-src`.
- A retry of a first message is matched to its chat by the session and message id.
- A retry of a first message is matched to its chat by the session and message id.
- Browser tests (another origin, a blocked site, hostile styles, keyboard only) are stage D.
  So far this was checked by hand in one browser, with a stand-in model.
