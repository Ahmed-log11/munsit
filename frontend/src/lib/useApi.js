import { useCallback, useEffect, useState } from "react";

// const { data, error, loading, reload } = useApi(() => api.problem(id), [id])
export function useApi(fn, deps = []) {
  const [state, setState] = useState({ data: undefined, error: null, loading: true });
  const [tick, setTick] = useState(0);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(fn, deps);
  useEffect(() => {
    let alive = true;
    setState((s) => ({ ...s, loading: true, error: null }));
    run().then(
      (data) => alive && setState({ data, error: null, loading: false }),
      (error) => alive && setState({ data: undefined, error, loading: false }),
    );
    return () => { alive = false; };
  }, [run, tick]);
  return { ...state, reload: () => setTick((n) => n + 1) };
}
