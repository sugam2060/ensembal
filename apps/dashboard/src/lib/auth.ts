// Login only. Accounts, roles and permissions belong to the API.
// Relative imports and no "server-only": the migration CLI loads this file too.
import { betterAuth } from "better-auth";
import { APIError, createAuthMiddleware } from "better-auth/api";
import { nextCookies } from "better-auth/next-js";
import { jwt } from "better-auth/plugins";
import { Pool } from "pg";

import { sendEmail } from "./email";
import { emailInToken } from "./token-email";
import { safePath } from "./safe-path";

const baseURL = process.env.BETTER_AUTH_URL ?? "http://localhost:3000";
const { GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET } = process.env;

// Without this, Better Auth falls back to a public default outside production.
const secret = process.env.BETTER_AUTH_SECRET;
if (!secret || secret.length < 32) {
  throw new Error("Set BETTER_AUTH_SECRET to at least 32 random characters.");
}

/**
 * Confirming an email also needs the password chosen at sign-up. Otherwise someone could
 * register your address, you click "confirm", and their password opens your account.
 */
const requirePasswordToConfirm = createAuthMiddleware(async (ctx) => {
  if (ctx.path !== "/verify-email") return;
  const password = decodeURIComponent(ctx.headers?.get("x-confirm-password") ?? "");
  // Read before the signature is checked: the endpoint itself rejects a forged token.
  const email = emailInToken(ctx.query?.token);
  const found = email
    ? await ctx.context.internalAdapter.findUserByEmail(email, { includeAccounts: true })
    : null;
  const hash = found?.accounts.find((account) => account.providerId === "credential")?.password;
  if (!password || !hash || !(await ctx.context.password.verify({ hash, password }))) {
    throw new APIError("UNAUTHORIZED", { message: "That password does not match this link." });
  }
});

export const googleEnabled = Boolean(GOOGLE_CLIENT_ID && GOOGLE_CLIENT_SECRET);

export const auth = betterAuth({
  baseURL,
  secret,
  hooks: { before: requirePasswordToConfirm },
  // Locally Next.js fills x-forwarded-for. In production this must name a header that the
  // proxy always overwrites, or clients can choose their own rate limit bucket.
  advanced: {
    ipAddress: { ipAddressHeaders: [process.env.CLIENT_IP_HEADER || "x-forwarded-for"] },
  },
  database: new Pool({ connectionString: process.env.DATABASE_URL }),
  // Browsers never need a JWT; the Next.js server asks for one directly.
  disabledPaths: ["/token"],
  rateLimit: {
    enabled: true,
    storage: "database",
    customRules: { "/verify-email": { window: 60, max: 5 } }, // it checks a password
  },
  emailAndPassword: {
    enabled: true,
    requireEmailVerification: true,
    minPasswordLength: 10,
    revokeSessionsOnPasswordReset: true,
    // Sign-up answers the same for a taken address, so tell its owner by email.
    onExistingUserSignUp: async ({ user }) => {
      sendEmail(
        user.email,
        "You already have a login",
        `Someone tried to sign up with this address. If it was you, sign in, or choose a new password:\n${baseURL}/forgot-password`,
      );
    },
    sendResetPassword: async ({ user, token }) => {
      sendEmail(
        user.email,
        "Reset your password",
        `Choose a new password:\n${baseURL}/reset-password/${token}\n\nIf you did not ask, ignore this.`,
      );
    },
  },
  emailVerification: {
    sendOnSignUp: true,
    sendOnSignIn: true,
    autoSignInAfterVerification: true,
    sendVerificationEmail: async ({ user, url, token }) => {
      // Our own page, so that opening the link does not use it up (mail scanners open links).
      const next = safePath(new URL(url).searchParams.get("callbackURL"));
      sendEmail(
        user.email,
        "Confirm your email",
        `Confirm your email address:\n${baseURL}/verify-email/${token}?next=${encodeURIComponent(next)}\n\nIf you did not sign up, ignore this and do not confirm.`,
      );
    },
  },
  socialProviders: googleEnabled
    ? { google: { clientId: GOOGLE_CLIENT_ID!, clientSecret: GOOGLE_CLIENT_SECRET! } }
    : {},
  plugins: [
    jwt({
      disableSettingJwtHeader: true,
      jwt: {
        expirationTime: "15m",
        // The API reads these names. Keep in step with apps/api/src/auth.
        definePayload: ({ user }) => ({
          email: user.email,
          email_verified: user.emailVerified,
          name: user.name,
        }),
      },
    }),
    nextCookies(), // must stay last
  ],
});
