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
 *
 * The request afterwards wakes an API that has gone to sleep, as one does on Render's free
 * tier: the worker inside it is what sends the email.
 */
export function sendEmail<T extends keyof Emails>(to: string, template: T, data: Emails[T]): void {
  pool.query("SELECT public.queue_email($1, $2, $3)", [to, template, data]).then(
    wakeApi,
    (error: unknown) => {
      // No address or link in logs.
      console.error("email not queued:", error instanceof Error ? error.name : "unknown");
    },
  );
}

function wakeApi(): void {
  // Only to wake it, so a failure changes nothing: the email stays queued.
  fetch(`${process.env.API_URL ?? "http://localhost:8000"}/health`, { cache: "no-store" }).catch(
    () => undefined,
  );
}
