import type { NextConfig } from "next";

// Every page depends on who is signed in, so nothing is prerendered or cached.
const nextConfig: NextConfig = {
  serverExternalPackages: ["pg"],
  // These paths carry tokens; keep them out of the request log.
  logging: { incomingRequests: { ignore: [/\/(reset-password|verify-email|invite|register|sign-in)/] } },
};

export default nextConfig;
