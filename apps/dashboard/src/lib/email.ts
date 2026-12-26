import { pool } from "./db";

/**
 * Queues an email; the API's worker sends it and retries.
 *
 * Not awaited by callers, so response time does not reveal whether an address exists.
 */
export function sendEmail(to: string, subject: string, text: string): void {
  pool.query("SELECT public.queue_email($1, $2, $3)", [to, subject, text]).catch((error: unknown) => {
    // No address or body in logs.
    console.error("email not queued:", error instanceof Error ? error.name : "unknown");
  });
}
