"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";

import { updateAccount } from "@/app/actions/account";
import { SubmitButton } from "@/components/shared/submit-button";
import { TextField } from "@/components/shared/text-field";
import { Form } from "@/components/ui/form";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { queryKeys } from "@/lib/query/keys";
import { createAccountSchema, type CreateAccountValues } from "@/types/account/create-account";

type Props = { tenantId: string; defaultValues: CreateAccountValues };

export function OrganizationForm({ tenantId, defaultValues }: Props) {
  const router = useRouter();
  const form = useForm<CreateAccountValues>({
    resolver: zodResolver(createAccountSchema),
    defaultValues,
  });
  const save = useApiMutation(
    (values: CreateAccountValues) => updateAccount(tenantId, values),
    {
      success: "Organization saved",
      invalidate: queryKeys.accounts,
      onSuccess: () => router.refresh(), // the name in the sidebar comes from the server
    },
  );
  return (
    <Form {...form}>
      <form
        noValidate
        className="space-y-4"
        onSubmit={form.handleSubmit((values) => save.mutate(values))}
      >
        <TextField control={form.control} name="name" label="Organization name" />
        <TextField
          control={form.control}
          name="websiteUrl"
          label="Website (optional)"
          type="url"
          placeholder="https://example.com"
        />
        <SubmitButton pending={save.isPending}>Save</SubmitButton>
      </form>
    </Form>
  );
}
