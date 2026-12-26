"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";

import { Notice } from "@/components/shared/notice";
import { SubmitButton } from "@/components/shared/submit-button";
import { TextField } from "@/components/shared/text-field";
import { Form } from "@/components/ui/form";
import { useAuthMutation } from "@/hooks/use-auth-mutation";
import { authClient } from "@/lib/auth-client";
import { forgotPasswordSchema, type ForgotPasswordValues } from "@/types/auth/forgot-password";

export function ForgotPasswordForm() {
  const form = useForm<ForgotPasswordValues>({
    resolver: zodResolver(forgotPasswordSchema),
    defaultValues: { email: "" },
  });
  const request = useAuthMutation(
    (values: ForgotPasswordValues) => authClient.requestPasswordReset(values),
    () => undefined,
  );
  if (request.isSuccess) {
    return <Notice>If that address has an account, a reset link is on its way.</Notice>;
  }
  return (
    <Form {...form}>
      <form
        method="post"
        noValidate
        className="space-y-4"
        onSubmit={form.handleSubmit((values) => request.mutate(values))}
      >
        <TextField control={form.control} name="email" label="Email" type="email" autoComplete="email" />
        <SubmitButton className="w-full" pending={request.isPending}>
          Send reset link
        </SubmitButton>
      </form>
    </Form>
  );
}
