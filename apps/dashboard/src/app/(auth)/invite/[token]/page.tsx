import Link from "next/link";

import { AcceptInvitation } from "@/components/InviteComponents/accept-invitation";
import { AuthCard } from "@/components/shared/auth-card";
import { Button } from "@/components/ui/button";
import { safePath } from "@/lib/safe-path";
import { getSession } from "@/lib/session";

export default async function Invite({ params }: PageProps<"/invite/[token]">) {
  const { token } = await params;
  const session = await getSession();
  const next = encodeURIComponent(safePath(`/invite/${token}`));
  return (
    <AuthCard
      title="You have been invited"
      description={
        session
          ? `You are signed in as ${session.user.email}. It must be the invited address.`
          : "Use the address the invitation was sent to."
      }
    >
      {session ? (
        <AcceptInvitation token={token} />
      ) : (
        <div className="grid gap-2">
          <Button asChild size="lg">
            <Link href={`/register?next=${next}`}>Create a login</Link>
          </Button>
          <Button asChild size="lg" variant="outline">
            <Link href={`/sign-in?next=${next}`}>Sign in</Link>
          </Button>
        </div>
      )}
    </AuthCard>
  );
}
