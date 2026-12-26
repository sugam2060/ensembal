"use client";

import { useRouter } from "next/navigation";

import { acceptInvitation } from "@/app/actions/account";
import { SubmitButton } from "@/components/shared/submit-button";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { queryKeys } from "@/lib/query/keys";

export function AcceptInvitation({ token }: { token: string }) {
  const router = useRouter();
  const accept = useApiMutation(acceptInvitation, {
    success: "Invitation accepted",
    invalidate: queryKeys.accounts,
    onSuccess: ({ tenant_id }) => router.push(`/accounts/${tenant_id}`),
  });
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        accept.mutate(token);
      }}
    >
      <SubmitButton className="w-full" pending={accept.isPending}>
        Accept invitation
      </SubmitButton>
    </form>
  );
}
