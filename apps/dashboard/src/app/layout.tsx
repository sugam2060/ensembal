import type { Metadata } from "next";
import Link from "next/link";

import { signOut } from "./actions";
import { getSession } from "@/lib/session";
import "./globals.css";

export const metadata: Metadata = {
  title: "Support platform",
  // Invitation, reset and confirmation links carry tokens in the path.
  referrer: "same-origin", // "no-referrer" would make form posts send Origin: null
};

export default async function RootLayout({ children }: LayoutProps<"/">) {
  const session = await getSession();
  return (
    <html lang="en">
      <body>
        <header>
          <Link href="/">Support platform</Link>
          {session && (
            <form action={signOut} className="inline">
              <span>{session.user.email}</span>
              <button>Sign out</button>
            </form>
          )}
        </header>
        <main>{children}</main>
      </body>
    </html>
  );
}
