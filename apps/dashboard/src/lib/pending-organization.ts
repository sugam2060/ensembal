// The organization from step 1. The account can only be created once the owner is signed
// in with a confirmed email, which is after a mail link or a trip to Google.
// Confirmed on another device, this is absent and the owner is asked for it again.
import {
  pendingOrganizationSchema,
  type RegisterOrganizationValues,
} from "@/types/auth/register-organization";

const KEY = "pending-organization";
const LIFETIME_MS = 24 * 60 * 60 * 1000;

export function savePendingOrganization(
  organization: RegisterOrganizationValues,
  email: string | null,
): void {
  const value = { ...organization, email: email?.toLowerCase() ?? null, savedAt: Date.now() };
  localStorage.setItem(KEY, JSON.stringify(value));
}

export function forgetPendingOrganization(): void {
  localStorage.removeItem(KEY);
}

/**
 * Returns the organization once. `confirmed` means this email typed it. After Google the email was not
 * known, so it may be someone else's on a shared browser: ask before using it.
 */
export function takePendingOrganization(
  email: string,
): (RegisterOrganizationValues & { confirmed: boolean }) | null {
  const raw = localStorage.getItem(KEY);
  forgetPendingOrganization();
  if (!raw) return null;
  try {
    const pending = pendingOrganizationSchema.parse(JSON.parse(raw));
    const theirs = pending.email === null || pending.email === email.toLowerCase();
    if (!theirs || Date.now() - pending.savedAt >= LIFETIME_MS) return null;
    const { name, websiteUrl } = pending;
    return { name, websiteUrl, confirmed: pending.email !== null };
  } catch {
    return null;
  }
}
