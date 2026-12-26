import Link from "next/link";

import { AuthCard } from "@/components/shared/auth-card";
import { ConfirmEmailForm } from "@/components/VerifyEmailComponents/confirm-email-form";
import { safePath } from "@/lib/safe-path";
import { emailInToken } from "@/lib/token-email";

export default async function VerifyEmail({
  params,
  searchParams,
}: PageProps<"/verify-email/[token]">) {
  const { token } = await params;
  const next = safePath((await searchParams).next);
  return (
    <AuthCard
      title="Confirm your email"
      description={emailInToken(token)}
      footer={
        <p>
          Did not sign up, or forgot it? <Link href="/forgot-password">Choose a new password</Link>
        </p>
      }
    >
      <ConfirmEmailForm token={token} next={next} />
    </AuthCard>
  );
}
