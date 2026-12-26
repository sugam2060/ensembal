"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";

import { SubmitButton } from "@/components/shared/submit-button";
import { TextField } from "@/components/shared/text-field";
import { Form } from "@/components/ui/form";
import { useAuthMutation } from "@/hooks/use-auth-mutation";
import { authClient } from "@/lib/auth-client";
import { confirmEmailSchema, type ConfirmEmailValues } from "@/types/auth/confirm-email";

export function ConfirmEmailForm({ token, next }: { token: string; next: string }) {
  const form = useForm<ConfirmEmailValues>({
    resolver: zodResolver(confirmEmailSchema),
    defaultValues: { password: "" },
  });
  const confirm = useAuthMutation(
    ({ password }: ConfirmEmailValues) =>
      authClient.verifyEmail({
        query: { token },
        // A header, so the password is never part of a URL.
        fetchOptions: { headers: { "x-confirm-password": encodeURIComponent(password) } },
      }),
    () => window.location.assign(next),
  );
  return (
    <Form {...form}>
      <form
        method="post"
        noValidate
        className="space-y-4"
        onSubmit={form.handleSubmit((values) => confirm.mutate(values))}
      >
        <TextField
          control={form.control}
          name="password"
          label="The password you chose"
          type="password"
          autoComplete="current-password"
        />
        <SubmitButton className="w-full" pending={confirm.isPending}>
          Confirm my email
        </SubmitButton>
      </form>
    </Form>
  );
}
