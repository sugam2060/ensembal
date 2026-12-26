"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";

import { TextField } from "@/components/shared/text-field";
import { Button } from "@/components/ui/button";
import { Form } from "@/components/ui/form";
import {
  registerOrganizationSchema,
  type RegisterOrganizationValues,
} from "@/types/auth/register-organization";

type Props = {
  defaultValues: RegisterOrganizationValues;
  onNext: (organization: RegisterOrganizationValues) => void;
};

export function OrganizationStep({ defaultValues, onNext }: Props) {
  const form = useForm<RegisterOrganizationValues>({
    resolver: zodResolver(registerOrganizationSchema),
    defaultValues,
  });
  return (
    <Form {...form}>
      <form
        method="post"
        noValidate
        className="space-y-4"
        onSubmit={form.handleSubmit(onNext)}
      >
        <TextField
          control={form.control}
          name="name"
          label="Organization name"
          autoComplete="organization"
          autoFocus
        />
        <TextField
          control={form.control}
          name="websiteUrl"
          label="Website (optional)"
          type="url"
          autoComplete="url"
          placeholder="https://example.com"
        />
        <Button type="submit" size="lg" className="w-full">
          Continue
        </Button>
      </form>
    </Form>
  );
}
