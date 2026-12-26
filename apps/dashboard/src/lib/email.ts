import { pool } from "./db";

/** The templates in apps/api/src/mail/templates that the dashboard sends, with their values. */
type Emails = {
  "verify-email": { action_url: string };
  "forgot-password": { action_url: string };
  "password-reset": { forgot_password_url: string };
  "existing-login": { forgot_password_url: string };
};

/**
 * Queues an email; the API's worker renders it, sends it and retries.
 *
 * Not awaited by callers, so response time does not reveal whether an address exists.
 */
export function sendEmail<T extends keyof Emails>(to: string, template: T, data: Emails[T]): void {
  pool.query("SELECT public.queue_email($1, $2, $3)", [to, template, data]).catch((error: unknown) => {
    // No address or link in logs.
    console.error("email not queued:", error instanceof Error ? error.name : "unknown");
  });
}
