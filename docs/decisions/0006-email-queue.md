# 0006: Email goes through a queue

## Context

Invitations made the request wait for the mail server and failed with it. Sign-up and password
emails were sent without waiting and lost if sending failed.

## Choice

- A request only calls `queue_email()` with a template name and its values. It stores them and
  defers a Procrastinate job in the caller's transaction. A worker process sends it.
- The worker renders the Jinja templates in `apps/api/src/mail/templates` as HTML with a plain-text
  copy. Both apps share one design, values are escaped, and whoever can call the function can only
  send one of our emails, not their own words.
- Both apps use that function, so retries and failure handling exist once.
- 6 attempts over about an hour. Only a 5xx refusal of the recipient gives up at once. A refused
  login or sender is our own setting, and can be fixed while the email waits.
- The worker has its own database login, a member of `app_worker`. Only it can read a waiting
  email's values or touch the queue. With the API's login, SQL injection could otherwise have read a
  password reset link before it was sent. The API can only add an email and see its status.
- The job carries only the email's id, since job arguments are logged.
- The values hold a secret link. They are cleared once the email is sent or given up, and the row is
  deleted after 7 days.
- Delivery is through SMTP, so the provider (Mailpit locally, Resend for real) is configuration.

## Why

The queue lives in Postgres, so an email cannot be lost between saving an invitation and sending it,
and the project needs no extra service. The spec already names Procrastinate, and ingestion will
use the same worker.

## Rejected

- **Sending after the response, in the web process.** A restart loses queued emails and retries.
- **Our own outbox and polling loop.** It means owning locking, retries and crash recovery.
- **A provider's HTTP API.** It ties the code to one provider for no feature we use.

## Limits

- Delivery is at least once: a worker that dies just after sending will send again.
- "Sent" means the provider accepted it. Bounces are not tracked.
- Sign-up and password emails are limited per client IP by Better Auth, not per recipient.
