"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useForm } from "react-hook-form";

import { SubmitButton } from "@/components/shared/submit-button";
import { TextField } from "@/components/shared/text-field";
import { Form } from "@/components/ui/form";
import { useAuthMutation } from "@/hooks/use-auth-mutation";
import { authClient } from "@/lib/auth-client";
import { signInSchema, type SignInValues } from "@/types/auth/sign-in";

export function SignInForm({ next }: { next: string }) {
  const form = useForm<SignInValues>({
    resolver: zodResolver(signInSchema),
    defaultValues: { email: "", password: "" },
  });
  const signIn = useAuthMutation(
    (values: SignInValues) => authClient.signIn.email({ ...values, callbackURL: next }),
    () => window.location.assign(next),
  );
  return (
    <Form {...form}>
      {/* method="post": a submit before the page is interactive must not put a password in the URL. */}
      <form
        method="post"
        noValidate
        className="space-y-4"
        onSubmit={form.handleSubmit((values) => signIn.mutate(values))}
      >
        <TextField control={form.control} name="email" label="Email" type="email" autoComplete="email" />
        <TextField
          control={form.control}
          name="password"
          label="Password"
          type="password"
          autoComplete="current-password"
        />
        <SubmitButton className="w-full" pending={signIn.isPending}>
          Sign in
        </SubmitButton>
        <p className="text-center text-sm">
          <Link href="/forgot-password" className="text-muted-foreground hover:text-foreground">
            Forgot your password?
          </Link>
        </p>
      </form>
    </Form>
  );
}
