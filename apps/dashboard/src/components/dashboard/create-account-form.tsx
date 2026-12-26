"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";

import { createAccount } from "@/app/actions/account";
import { SubmitButton } from "@/components/shared/submit-button";
import { TextField } from "@/components/shared/text-field";
import { Form } from "@/components/ui/form";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { queryKeys } from "@/lib/query/keys";
import { createAccountSchema, type CreateAccountValues } from "@/types/account/create-account";

const EMPTY: CreateAccountValues = { name: "", websiteUrl: "" };

export function CreateAccountForm({ defaultValues = EMPTY }: { defaultValues?: CreateAccountValues }) {
  const router = useRouter();
  const form = useForm<CreateAccountValues>({
    resolver: zodResolver(createAccountSchema),
    defaultValues,
  });
  const create = useApiMutation(createAccount, {
    success: "Account created",
    invalidate: queryKeys.accounts,
    onSuccess: ({ id }) => router.push(`/accounts/${id}`),
  });
  return (
    <Form {...form}>
      <form
        noValidate
        className="space-y-4"
        onSubmit={form.handleSubmit((values) => create.mutate(values))}
      >
        <TextField control={form.control} name="name" label="Organization name" />
        <TextField
          control={form.control}
          name="websiteUrl"
          label="Website (optional)"
          type="url"
          placeholder="https://example.com"
        />
        <SubmitButton pending={create.isPending}>Create account</SubmitButton>
      </form>
    </Form>
  );
}
