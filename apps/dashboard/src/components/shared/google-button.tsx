"use client";

import { FcGoogle } from "react-icons/fc";

import { Button } from "@/components/ui/button";
import { authClient } from "@/lib/auth-client";

export function GoogleButton({ next }: { next: string }) {
  return (
    <Button
      type="button"
      variant="outline"
      size="lg"
      className="w-full"
      onClick={() => void authClient.signIn.social({ provider: "google", callbackURL: next })}
    >
      <FcGoogle aria-hidden="true" />
      Continue with Google
    </Button>
  );
}
