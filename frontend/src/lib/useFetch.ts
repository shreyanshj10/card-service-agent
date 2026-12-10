import { useCallback, useEffect, useState } from "react";

/** Load something when the component mounts, with a way to load it again. */
export function useFetch<T>(load: () => Promise<T>) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(() => {
    load().then(
      (value) => {
        setData(value);
        setError(null);
      },
      (reason: Error) => setError(reason.message),
    );
  }, [load]);

  useEffect(reload, [reload]);
  return { data, error, reload };
}
