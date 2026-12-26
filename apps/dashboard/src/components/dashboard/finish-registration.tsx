"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { createAccount } from "@/app/actions/account";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { takePendingOrganization } from "@/lib/pending-organization";
import { queryKeys } from "@/lib/query/keys";

/** Creates the organization named during registration, for a new owner with no account yet. */
export function FinishRegistration({ email }: { email: string }) {
  const router = useRouter();
  const { mutate } = useApiMutation(createAccount, {
    success: "Organization created",
    invalidate: queryKeys.accounts,
    onSuccess: ({ id }) => router.push(`/accounts/${id}`),
  });
  useEffect(() => {
    // Taking the name removes it, so a second run cannot create a second organization.
    const name = takePendingOrganization(email);
    if (name) mutate({ name, websiteUrl: "" });
  }, [email, mutate]);
  return null;
}
