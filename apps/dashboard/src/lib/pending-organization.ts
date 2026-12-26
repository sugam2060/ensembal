// The organization name from step 1. The account can only be created once the owner is signed
// in with a confirmed email, which is after a mail link or a trip to Google.
// Confirmed on another device, this is absent and the owner is asked for the name again.
import { pendingOrganizationSchema } from "@/types/auth/register-organization";

const KEY = "pending-organization";
const LIFETIME_MS = 24 * 60 * 60 * 1000;

export function savePendingOrganization(name: string, email: string | null): void {
  const value = { name, email: email?.toLowerCase() ?? null, savedAt: Date.now() };
  localStorage.setItem(KEY, JSON.stringify(value));
}

export function forgetPendingOrganization(): void {
  localStorage.removeItem(KEY);
}

/** Returns the name once, and only to the person who typed it. */
export function takePendingOrganization(email: string): string | null {
  const raw = localStorage.getItem(KEY);
  forgetPendingOrganization();
  if (!raw) return null;
  try {
    const pending = pendingOrganizationSchema.parse(JSON.parse(raw));
    const theirs = pending.email === null || pending.email === email.toLowerCase();
    return theirs && Date.now() - pending.savedAt < LIFETIME_MS ? pending.name : null;
  } catch {
    return null;
  }
}
