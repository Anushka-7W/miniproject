import { useEffect, useRef, useState } from 'react';

/* Loads data, optionally polling. Keeps showing the previous data while refreshing. */
export function useLoader(fn, deps, intervalMs = 0) {
  const [state, setState] = useState({ data: null, error: '', loading: true });
  const [tick, setTick] = useState(0);
  const fnRef = useRef(fn);
  fnRef.current = fn;

  useEffect(() => {
    let alive = true;
    const run = async () => {
      try {
        const data = await fnRef.current();
        if (alive) setState({ data, error: '', loading: false });
      } catch (e) {
        if (alive && e.status !== 401) setState((s) => ({ ...s, error: e.message, loading: false }));
      }
    };
    setState((s) => (s.data ? s : { ...s, loading: true }));
    run();
    const t = intervalMs ? setInterval(run, intervalMs) : null;
    return () => {
      alive = false;
      if (t) clearInterval(t);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick, intervalMs]);

  return { ...state, reload: () => setTick((t) => t + 1) };
}

export function useDebounced(value, ms = 300) {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}