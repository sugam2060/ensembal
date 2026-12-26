import { useMutation, useQueryClient, type QueryKey } from "@tanstack/react-query";
import { toast } from "sonner";

import type { Result } from "@/types/api/result";

type Options<T> = {
  success?: string;
  invalidate?: QueryKey;
  onSuccess?: (data: T) => void;
};

/** Run a server action: toast the outcome and refetch what it changed. */
export function useApiMutation<V, T>(
  action: (variables: V) => Promise<Result<T>>,
  { success, invalidate, onSuccess }: Options<T> = {},
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (variables: V) => {
      const result = await action(variables);
      if (!result.ok) throw new Error(result.error);
      return result.data;
    },
    onSuccess: async (data) => {
      if (success) toast.success(success);
      if (invalidate) await queryClient.invalidateQueries({ queryKey: invalidate });
      onSuccess?.(data);
    },
    onError: (error) => toast.error(error.message),
  });
}
