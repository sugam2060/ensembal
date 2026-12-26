import { ResetPasswordForm } from "@/components/auth-forms";

export default async function ResetPassword({ params }: PageProps<"/reset-password/[token]">) {
  const { token } = await params;
  return (
    <>
      <h1>Choose a new password</h1>
      <ResetPasswordForm token={token} />
    </>
  );
}
