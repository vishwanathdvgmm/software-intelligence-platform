import { useState, useEffect, useCallback } from "react";
import { LoadState } from "../types";

interface UseApiResult<T> {
  data: T | null;
  state: LoadState;
  error: Error | null;
  refetch: () => Promise<void>;
}

export function useApi<T>(
  apiFn: () => Promise<T>,
  deps: any[] = [],
): UseApiResult<T> {
  const [data, setData] = useState<T | null>(null);
  const [state, setState] = useState<LoadState>("initial");
  const [error, setError] = useState<Error | null>(null);

  const fetchResource = useCallback(async () => {
    setState("loading");
    setError(null);
    try {
      const result = await apiFn();
      setData(result);
      setState("loaded");
    } catch (err) {
      if (err instanceof Error) {
        setError(err);
        // Map common errors
        if (
          err.message.includes("fetch failed") ||
          err.message.includes("Network")
        ) {
          setState("unavailable");
        } else {
          setState("error");
        }
      } else {
        setError(new Error("Unknown error"));
        setState("error");
      }
    }
  }, [apiFn]);

  useEffect(() => {
    fetchResource();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  return { data, state, error, refetch: fetchResource };
}
