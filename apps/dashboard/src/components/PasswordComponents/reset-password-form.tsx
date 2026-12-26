"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useForm } from "react-hook-form";

import { Notice } from "@/components/shared/notice";
import { SubmitButton } from "@/components/shared/submit-button";
import { TextField } from "@/components/shared/text-field";
import { Form } from "@/components/ui/form";
import { useAuthMutation } from "@/hooks/use-auth-mutation";
import { authClient } from "@/lib/auth-client";
import { resetPasswordSchema, type ResetPasswordValues } from "@/types/auth/reset-password";

export function ResetPasswordForm({ token }: { token: string }) {
  const form = useForm<ResetPasswordValues>({
    resolver: zodResolver(resetPasswordSchema),
    defaultValues: { password: "" },
  });
  const reset = useAuthMutation(
    ({ password }: ResetPasswordValues) =>
      authClient.resetPassword({ token, newPassword: password }),
    () => undefined,
  );
  if (reset.isSuccess) {
    return (
      <Notice>
        Password changed.{" "}
        <Link href="/sign-in" className="underline underline-offset-4">
          Sign in
        </Link>
      </Notice>
    );
  }
  return (
    <Form {...form}>
      <form
        method="post"
        noValidate
        className="space-y-4"
        onSubmit={form.handleSubmit((values) => reset.mutate(values))}
      >
        <TextField
          control={form.control}
          name="password"
          label="New password"
          type="password"
          autoComplete="new-password"
          placeholder="At least 10 characters"
        />
        <SubmitButton className="w-full" pending={reset.isPending}>
          Save password
        </SubmitButton>
      </form>
    </Form>
  );
}
