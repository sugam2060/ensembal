import Link from "next/link";

import { ForgotPasswordForm } from "@/components/PasswordComponents/forgot-password-form";
import { AuthCard } from "@/components/shared/auth-card";

export default function ForgotPassword() {
  return (
    <AuthCard
      title="Reset your password"
      description="We will email you a link to choose a new one."
      footer={<Link href="/sign-in">Back to sign in</Link>}
    >
      <ForgotPasswordForm />
    </AuthCard>
  );
}
