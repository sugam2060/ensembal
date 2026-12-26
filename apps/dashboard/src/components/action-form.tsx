"use client";

import { useActionState, type ReactNode } from "react";

export type FormState = { error?: string; message?: string };

type Props = {
  action: (state: FormState, form: FormData) => Promise<FormState>;
  submit: string;
  children?: ReactNode;
  inline?: boolean;
};

/** A form for a server action that shows what went wrong. */
export function ActionForm({ action, submit, children, inline }: Props) {
  const [state, run, pending] = useActionState(action, {});
  return (
    <form action={run} className={inline ? "inline" : undefined}>
      {children}
      <button disabled={pending}>{submit}</button>
      {state.error && <p role="alert">{state.error}</p>}
      {state.message && <p role="status">{state.message}</p>}
    </form>
  );
}
