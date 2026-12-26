"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";

import { Notice } from "@/components/shared/notice";
import { SubmitButton } from "@/components/shared/submit-button";
import { TextField } from "@/components/shared/text-field";
import { Form } from "@/components/ui/form";
import { useAuthMutation } from "@/hooks/use-auth-mutation";
import { authClient } from "@/lib/auth-client";
import { signUpSchema, type SignUpValues } from "@/types/auth/sign-up";

export function SignUpForm({ next }: { next: string }) {
  const form = useForm<SignUpValues>({
    resolver: zodResolver(signUpSchema),
    defaultValues: { name: "", email: "", password: "" },
  });
  const signUp = useAuthMutation(
    (values: SignUpValues) => authClient.signUp.email({ ...values, callbackURL: next }),
    () => undefined,
  );
  if (signUp.isSuccess) return <Notice>Check your email for a link to confirm your address.</Notice>;
  return (
    <Form {...form}>
      <form
        method="post"
        noValidate
        className="space-y-4"
        onSubmit={form.handleSubmit((values) => signUp.mutate(values))}
      >
        <TextField control={form.control} name="name" label="Your name" autoComplete="name" />
        <TextField control={form.control} name="email" label="Email" type="email" autoComplete="email" />
        <TextField
          control={form.control}
          name="password"
          label="Password"
          type="password"
          autoComplete="new-password"
          placeholder="At least 10 characters"
        />
        <SubmitButton className="w-full" pending={signUp.isPending}>
          Create account
        </SubmitButton>
      </form>
    </Form>
  );
}
