import { ResetPasswordForm } from "@/components/PasswordComponents/reset-password-form";
import { AuthCard } from "@/components/shared/auth-card";

export default async function ResetPassword({ params }: PageProps<"/reset-password/[token]">) {
  const { token } = await params;
  return (
    <AuthCard title="Choose a new password">
      <ResetPasswordForm token={token} />
    </AuthCard>
  );
}
