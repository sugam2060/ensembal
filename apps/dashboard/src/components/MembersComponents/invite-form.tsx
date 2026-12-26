"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm, useWatch } from "react-hook-form";

import { inviteMember } from "@/app/actions/member";
import { AccessSelect } from "@/components/MembersComponents/access-select";
import { SubmitButton } from "@/components/shared/submit-button";
import { TextField } from "@/components/shared/text-field";
import { Form, FormControl, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { queryKeys } from "@/lib/query/keys";
import { inviteSchema, type InviteValues } from "@/types/member/invite";
import type { Workspace } from "@/types/workspace/workspace";

type Props = {
  tenantId: string;
  workspaces: Workspace[];
  isOwner: boolean;
  onSent: () => void;
};

export function InviteForm({ tenantId, workspaces, isOwner, onSent }: Props) {
  const form = useForm<InviteValues>({
    resolver: zodResolver(inviteSchema),
    defaultValues: {
      email: "",
      accountRole: "member",
      workspaces: workspaces.map((w) => ({ assistantId: w.id, access: "none" })),
    },
  });
  const invite = useApiMutation((values: InviteValues) => inviteMember(tenantId, values), {
    success: "Invitation on its way",
    invalidate: queryKeys.invitations(tenantId),
    onSuccess: onSent,
  });
  const role = useWatch({ control: form.control, name: "accountRole" });
  return (
    <Form {...form}>
      <form
        noValidate
        className="space-y-4"
        onSubmit={form.handleSubmit((values) => invite.mutate(values))}
      >
        <TextField control={form.control} name="email" label="Email" type="email" />
        <FormField
          control={form.control}
          name="accountRole"
          render={({ field }) => (
            <FormItem>
              <FormLabel>Role</FormLabel>
              <Select value={field.value} onValueChange={field.onChange}>
                <FormControl>
                  <SelectTrigger className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                </FormControl>
                <SelectContent>
                  <SelectItem value="member">Member, only chosen assistants</SelectItem>
                  {isOwner && <SelectItem value="admin">Admin, every assistant</SelectItem>}
                </SelectContent>
              </Select>
              <FormMessage />
            </FormItem>
          )}
        />
        {role === "member" &&
          workspaces.map((workspace, index) => (
            <FormField
              key={workspace.id}
              control={form.control}
              name={`workspaces.${index}.access`}
              render={({ field }) => (
                <FormItem className="flex items-center justify-between gap-3">
                  <FormLabel className="truncate">{workspace.name}</FormLabel>
                  <AccessSelect
                    label={`Access to ${workspace.name}`}
                    value={field.value}
                    onChange={field.onChange}
                  />
                </FormItem>
              )}
            />
          ))}
        <SubmitButton className="w-full" pending={invite.isPending}>
          Send invitation
        </SubmitButton>
      </form>
    </Form>
  );
}
