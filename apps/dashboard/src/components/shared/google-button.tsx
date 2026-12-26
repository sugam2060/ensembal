"use client";

import { FcGoogle } from "react-icons/fc";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { authClient } from "@/lib/auth-client";
import type { GoogleMode } from "@/types/auth/google";

type Props = { mode: GoogleMode; next: string; onBeforeSignIn?: () => void };

/** The Google button with the divider below it. */
export function GoogleButton({ mode, next, onBeforeSignIn }: Props) {
  if (mode === "off") return null;

  async function signIn() {
    onBeforeSignIn?.();
    const { error } = await authClient.signIn.social({ provider: "google", callbackURL: next });
    if (error) toast.error("Google sign-in did not start. Try again.");
  }

  return (
    <div className="space-y-4">
      <Button
        type="button"
        variant="outline"
        size="lg"
        className="w-full"
        disabled={mode === "setup"}
        onClick={() => void signIn()}
      >
        <FcGoogle aria-hidden="true" />
        Continue with Google
      </Button>
      {mode === "setup" && (
        <p className="text-center text-xs text-muted-foreground">
          Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to turn this on.
        </p>
      )}
      <div className="flex items-center gap-3 text-xs text-muted-foreground">
        <span className="h-px flex-1 bg-border" />
        or
        <span className="h-px flex-1 bg-border" />
      </div>
    </div>
  );
}
