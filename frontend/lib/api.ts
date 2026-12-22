import { useCallback, useEffect, useState } from "react";

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const write = method !== "GET";
  let r: Response;
  try {
    r = await fetch(`/api${path}`, {
      method, cache: "no-store",
      headers: write ? { "Content-Type": "application/json" } : undefined,
      body: write ? JSON.stringify(body ?? {}) : undefined,
    });
  } catch {
    throw new Error("Não foi possível falar com o servidor. Verifique sua conexão.");
  }
  if (r.status === 401 && path !== "/login") {
    window.location.href = "/login";
    throw new Error("Sessão expirada.");
  }
  const data = await r.json().catch(() => null);
  if (!r.ok) throw new Error(typeof data?.detail === "string" ? data.detail : `O servidor respondeu com erro ${r.status}.`);
  return data as T;
}

/** Leitura com estados de carregamento e erro. `path` nulo adia a consulta. */
export function useApi<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!path) return;
    let live = true;
    setError(null);
    api<T>(path).then((d) => live && setData(d), (e: Error) => live && setError(e.message));
    return () => { live = false; };
  }, [path, tick]);
  return { data, error, reload: useCallback(() => setTick((t) => t + 1), []) };
}
