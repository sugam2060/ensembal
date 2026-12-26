"use client";

import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { createAccount } from "@/app/actions/account";
import { CreateAccountForm } from "@/components/dashboard/create-account-form";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { takePendingOrganization } from "@/lib/pending-organization";
import { queryKeys } from "@/lib/query/keys";

/** Finishes registration for a new owner with no account yet. */
export function FinishRegistration({ email }: { email: string }) {
  const router = useRouter();
  const { mutate } = useApiMutation(createAccount, {
    success: "Organization created",
    invalidate: queryKeys.accounts,
    onSuccess: ({ id }) => router.push(`/accounts/${id}`),
  });
  // Read in the browser only, and once: taking it removes it.
  const { data: pending } = useQuery({
    queryKey: ["pending-organization", email],
    queryFn: () => takePendingOrganization(email),
    staleTime: Infinity,
    gcTime: 0,
  });
  useEffect(() => {
    if (pending?.confirmed) mutate({ name: pending.name, websiteUrl: pending.websiteUrl });
  }, [pending, mutate]);
  if (!pending || pending.confirmed) return null;
  return (
    <section className="mb-6 space-y-3 rounded-lg border bg-card p-4">
      <h2 className="text-sm font-medium">Finish creating your organization</h2>
      <CreateAccountForm
        defaultValues={{ name: pending.name, websiteUrl: pending.websiteUrl }}
      />
    </section>
  );
}
