"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import type { ReactNode } from "react";
import { useForm } from "react-hook-form";
import { LuArrowLeft } from "react-icons/lu";

import { Notice } from "@/components/shared/notice";
import { SubmitButton } from "@/components/shared/submit-button";
import { TextField } from "@/components/shared/text-field";
import { Button } from "@/components/ui/button";
import { Form } from "@/components/ui/form";
import { useAuthMutation } from "@/hooks/use-auth-mutation";
import { authClient } from "@/lib/auth-client";
import { savePendingOrganization } from "@/lib/pending-organization";
import type { RegisterOrganizationValues } from "@/types/auth/register-organization";
import { signUpSchema, type SignUpValues } from "@/types/auth/sign-up";

type Props = {
  next: string;
  /** Other ways to sign up, shown above the fields until the form is sent. */
  alternative?: ReactNode;
  /** Set when registering a new organization. */
  organization?: RegisterOrganizationValues;
  defaultValues?: SignUpValues;
  onBack?: (values: SignUpValues) => void;
};

const EMPTY: SignUpValues = { name: "", email: "", password: "", confirmPassword: "" };

export function SignUpForm({
  next,
  alternative,
  organization,
  defaultValues = EMPTY,
  onBack,
}: Props) {
  const form = useForm<SignUpValues>({ resolver: zodResolver(signUpSchema), defaultValues });
  const signUp = useAuthMutation(
    ({ name, email, password }: SignUpValues) => {
      if (organization) savePendingOrganization(organization, email);
      return authClient.signUp.email({ name, email, password, callbackURL: next });
    },
    () => undefined,
  );
  if (signUp.isSuccess) return <Notice>Check your email for a link to confirm your address.</Notice>;
  return (
    <Form {...form}>
      {alternative}
      <form
        method="post"
        noValidate
        className="space-y-4"
        onSubmit={form.handleSubmit((values) => signUp.mutate(values))}
      >
        <TextField
          control={form.control}
          name="name"
          label="Your name"
          autoComplete="name"
          autoFocus
        />
        <TextField control={form.control} name="email" label="Email" type="email" autoComplete="email" />
        <TextField
          control={form.control}
          name="password"
          label="Password"
          type="password"
          autoComplete="new-password"
          placeholder="At least 10 characters"
        />
        <TextField
          control={form.control}
          name="confirmPassword"
          label="Confirm password"
          type="password"
          autoComplete="new-password"
        />
        <div className="flex gap-2">
          {onBack && (
            <Button type="button" variant="ghost" size="lg" onClick={() => onBack(form.getValues())}>
              <LuArrowLeft aria-hidden="true" />
              Back
            </Button>
          )}
          <SubmitButton className="flex-1" pending={signUp.isPending}>
            Create account
          </SubmitButton>
        </div>
      </form>
    </Form>
  );
}
