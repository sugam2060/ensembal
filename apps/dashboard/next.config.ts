import type { NextConfig } from "next";

// Every page depends on who is signed in, so nothing is prerendered or cached.
const nextConfig: NextConfig = {
  serverExternalPackages: ["pg"],
  logging: {
    // These paths carry tokens; keep them out of the request log.
    incomingRequests: { ignore: [/\/(reset-password|verify-email|invite|register|sign-in)/] },
    // Dev mode otherwise prints every server action's arguments, tokens and emails included.
    serverFunctions: false,
  },
};

export default nextConfig;
