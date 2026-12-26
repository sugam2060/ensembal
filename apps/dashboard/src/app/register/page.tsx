import Link from "next/link";

import { RegisterForm } from "@/components/auth-forms";
import { googleEnabled } from "@/lib/auth";
import { safePath } from "@/lib/safe-path";

export default async function Register({ searchParams }: PageProps<"/register">) {
  const next = safePath((await searchParams).next);
  return (
    <>
      <h1>Create your login</h1>
      <RegisterForm next={next} google={googleEnabled} />
      <p>
        <Link href={`/sign-in?next=${encodeURIComponent(next)}`}>I already have one</Link>
      </p>
    </>
  );
}
