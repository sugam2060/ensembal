"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { syncMyName } from "@/app/actions/account";
import { SubmitButton } from "@/components/shared/submit-button";
import { TextField } from "@/components/shared/text-field";
import { Form } from "@/components/ui/form";
import { useAuthMutation } from "@/hooks/use-auth-mutation";
import { authClient } from "@/lib/auth-client";
import { profileSchema, type ProfileValues } from "@/types/auth/account-settings";

export function ProfileForm({ name }: { name: string }) {
  const router = useRouter();
  const form = useForm<ProfileValues>({
    resolver: zodResolver(profileSchema),
    defaultValues: { name },
  });
  const save = useAuthMutation(
    (values: ProfileValues) => authClient.updateUser(values),
    () => {
      void syncMyName().then((result) => {
        if (result.ok) toast.success("Name saved");
        else toast.error("Saved, but member lists still show the old name. Save again.");
        router.refresh();
      });
    },
  );
  return (
    <Form {...form}>
      <form
        noValidate
        className="space-y-4"
        onSubmit={form.handleSubmit((values) => save.mutate(values))}
      >
        <TextField control={form.control} name="name" label="Your name" autoComplete="name" />
        <SubmitButton pending={save.isPending}>Save</SubmitButton>
      </form>
    </Form>
  );
}
