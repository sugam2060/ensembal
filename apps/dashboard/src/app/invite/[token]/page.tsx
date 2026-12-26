import Link from "next/link";

import { acceptInvitation } from "@/app/actions";
import { ActionForm } from "@/components/action-form";
import { safePath } from "@/lib/safe-path";
import { getSession } from "@/lib/session";

export default async function Invite({ params }: PageProps<"/invite/[token]">) {
  const { token } = await params;
  const session = await getSession();
  const next = encodeURIComponent(safePath(`/invite/${token}`));
  return (
    <>
      <h1>You have been invited</h1>
      {session ? (
        <>
          <p>
            You are signed in as {session.user.email}. It must be the address the invitation was sent
            to.
          </p>
          <ActionForm action={acceptInvitation} submit="Accept invitation">
            <input type="hidden" name="token" value={token} />
          </ActionForm>
        </>
      ) : (
        <p>
          <Link href={`/register?next=${next}`}>Create a login</Link> or{" "}
          <Link href={`/sign-in?next=${next}`}>sign in</Link> with the invited address to accept.
        </p>
      )}
    </>
  );
}
