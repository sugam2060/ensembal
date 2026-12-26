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

type Props = { defaultName: string; onNext: (name: string) => void };

export function OrganizationStep({ defaultName, onNext }: Props) {
  const form = useForm<RegisterOrganizationValues>({
    resolver: zodResolver(registerOrganizationSchema),
    defaultValues: { name: defaultName },
  });
  return (
    <Form {...form}>
      <form
        method="post"
        noValidate
        className="space-y-4"
        onSubmit={form.handleSubmit(({ name }) => onNext(name))}
      >
        <TextField
          control={form.control}
          name="name"
          label="Organization name"
          autoComplete="organization"
          autoFocus
        />
        <Button type="submit" size="lg" className="w-full">
          Continue
        </Button>
      </form>
    </Form>
  );
}
