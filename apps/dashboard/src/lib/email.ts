import nodemailer from "nodemailer";

const transport = nodemailer.createTransport({
  host: process.env.SMTP_HOST ?? "localhost",
  port: Number(process.env.SMTP_PORT ?? 1025),
  // Never send a password, or the links in our emails, over an unencrypted connection.
  requireTLS: Boolean(process.env.SMTP_USERNAME),
  auth: process.env.SMTP_USERNAME
    ? { user: process.env.SMTP_USERNAME, pass: process.env.SMTP_PASSWORD }
    : undefined,
});

/** Not awaited by callers, so response time does not reveal whether an address exists. */
export function sendEmail(to: string, subject: string, text: string): void {
  const from = process.env.EMAIL_FROM ?? "no-reply@support-platform.local";
  transport.sendMail({ from, to, subject, text }).catch((error: unknown) => {
    // No address or body in logs.
    console.error("email failed:", error instanceof Error ? error.name : "unknown");
  });
}
