import { useMutation } from "@tanstack/react-query";
import { toast } from "sonner";

type Outcome = { error: { message?: string | undefined; status: number } | null };

/** Calls Better Auth over HTTP (so its rate limits apply) and toasts what went wrong. */
export function useAuthMutation<V>(send: (values: V) => Promise<Outcome>, onSuccess: () => void) {
  return useMutation({
    mutationFn: async (values: V) => {
      const { error } = await send(values);
      if (!error) return;
      throw new Error(
        error.status === 429
          ? "Too many attempts. Wait a minute and try again."
          : (error.message ?? "That did not work."),
      );
    },
    onSuccess,
    onError: (error) => toast.error(error.message),
  });
}
