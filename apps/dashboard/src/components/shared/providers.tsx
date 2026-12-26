"use client";

import { QueryClientProvider } from "@tanstack/react-query";
import { ThemeProvider } from "next-themes";
import type { ReactNode } from "react";

import { Toaster } from "@/components/ui/sonner";
import { getQueryClient } from "@/lib/query/client";

// next-themes renders an inline script. The server's copy sets the theme before paint; React 19
// warns about rendering it again in the browser, so there it is marked as plain data.
const themeScript = typeof window === "undefined" ? {} : { type: "application/json" };

export function Providers({ children }: { children: ReactNode }) {
  return (
    <ThemeProvider
      attribute="class"
      defaultTheme="dark"
      enableSystem
      disableTransitionOnChange
      scriptProps={themeScript}
    >
      <QueryClientProvider client={getQueryClient()}>
        {children}
        <Toaster position="bottom-right" />
      </QueryClientProvider>
    </ThemeProvider>
  );
}
