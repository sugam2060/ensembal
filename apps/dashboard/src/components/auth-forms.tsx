"use client";

// These call Better Auth over HTTP, not from the server, so its rate limits apply.
import Link from "next/link";
import { useState, type FormEvent } from "react";

import { authClient } from "@/lib/auth-client";

type Outcome = { error: { message?: string; status: number } | null };

function useSubmit(send: (form: FormData) => Promise<Outcome>, onSuccess: () => void) {
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setError("");
    const result = await send(new FormData(event.currentTarget));
    setPending(false);
    if (!result.error) return onSuccess();
    setError(
      result.error.status === 429
        ? "Too many attempts. Wait a minute and try again."
        : (result.error.message ?? "That did not work."),
    );
  }
  return { error, pending, onSubmit };
}

const text = (form: FormData, name: string) => String(form.get(name) ?? "");

function GoogleButton({ next }: { next: string }) {
  return (
    <button
      type="button"
      onClick={() => authClient.signIn.social({ provider: "google", callbackURL: next })}
    >
      Continue with Google
    </button>
  );
}

function Password({ label = "Password", isNew }: { label?: string; isNew?: boolean }) {
  return (
    <label>
      {label}
      <input
        name="password"
        type="password"
        required
        minLength={isNew ? 10 : undefined}
        maxLength={128}
        autoComplete={isNew ? "new-password" : "current-password"}
      />
    </label>
  );
}

function Email() {
  return (
    <label>
      Email
      <input name="email" type="email" required autoComplete="email" />
    </label>
  );
}

export function RegisterForm({ next, google }: { next: string; google: boolean }) {
  const [sent, setSent] = useState(false);
  const { error, pending, onSubmit } = useSubmit(
    (form) =>
      authClient.signUp.email({
        name: text(form, "name"),
        email: text(form, "email"),
        password: text(form, "password"),
        callbackURL: next,
      }),
    () => setSent(true),
  );
  if (sent) return <p role="status">Check your email for a link to confirm your address.</p>;
  return (
    <form onSubmit={onSubmit}>
      <label>
        Your name
        <input name="name" required maxLength={200} autoComplete="name" />
      </label>
      <Email />
      <Password isNew label="Password (10 characters or more)" />
      <button disabled={pending}>Create account</button>
      {google && <GoogleButton next={next} />}
      {error && <p role="alert">{error}</p>}
    </form>
  );
}

export function SignInForm({ next, google }: { next: string; google: boolean }) {
  const { error, pending, onSubmit } = useSubmit(
    (form) =>
      authClient.signIn.email({
        email: text(form, "email"),
        password: text(form, "password"),
        callbackURL: next,
      }),
    () => window.location.assign(next),
  );
  return (
    <form onSubmit={onSubmit}>
      <Email />
      <Password />
      <button disabled={pending}>Sign in</button>
      {google && <GoogleButton next={next} />}
      {error && <p role="alert">{error}</p>}
    </form>
  );
}

export function ConfirmEmailForm({ token, next }: { token: string; next: string }) {
  const { error, pending, onSubmit } = useSubmit(
    (form) =>
      authClient.verifyEmail({
        query: { token },
        // A header, so the password is never part of a URL.
        fetchOptions: {
          headers: { "x-confirm-password": encodeURIComponent(text(form, "password")) },
        },
      }),
    () => window.location.assign(next),
  );
  return (
    <form onSubmit={onSubmit}>
      <Password label="The password you chose" />
      <button disabled={pending}>Confirm my email</button>
      {error && <p role="alert">{error}</p>}
    </form>
  );
}

export function ForgotPasswordForm() {
  const [sent, setSent] = useState(false);
  const { error, pending, onSubmit } = useSubmit(
    (form) => authClient.requestPasswordReset({ email: text(form, "email") }),
    () => setSent(true),
  );
  if (sent) return <p role="status">If that address has an account, a reset link is on its way.</p>;
  return (
    <form onSubmit={onSubmit}>
      <Email />
      <button disabled={pending}>Send reset link</button>
      {error && <p role="alert">{error}</p>}
    </form>
  );
}

export function ResetPasswordForm({ token }: { token: string }) {
  const [saved, setSaved] = useState(false);
  const { error, pending, onSubmit } = useSubmit(
    (form) => authClient.resetPassword({ token, newPassword: text(form, "password") }),
    () => setSaved(true),
  );
  if (saved) {
    return (
      <p role="status">
        Password changed. <Link href="/sign-in">Sign in</Link>
      </p>
    );
  }
  return (
    <form onSubmit={onSubmit}>
      <Password isNew label="New password (10 characters or more)" />
      <button disabled={pending}>Save password</button>
      {error && <p role="alert">{error}</p>}
    </form>
  );
}
