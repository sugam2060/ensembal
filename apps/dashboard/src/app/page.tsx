import Link from "next/link";

import { read, type Account } from "@/lib/api";
import { requireSession } from "@/lib/session";

export default async function Home() {
  await requireSession();
  const accounts = await read<Account[]>("/v1/tenants");
  return (
    <>
      <h1>Your accounts</h1>
      {accounts.length === 0 && <p>You do not belong to an account yet.</p>}
      <ul>
        {accounts.map((account) => (
          <li key={account.id}>
            <Link href={`/accounts/${account.id}`}>{account.name}</Link> ({account.role})
          </li>
        ))}
      </ul>
      <Link href="/accounts/new">Create an account for your organization</Link>
    </>
  );
}
