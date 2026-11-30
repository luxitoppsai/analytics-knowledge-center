// Tipos y lectura de la API (app/kc_app/main.py). Las respuestas se guardan por URL durante la sesión.
import { useEffect, useState } from "react";

export type Repo = {
  repo: string;
  url: string;
  project: string | null;
  battlefield: string | null;
  owner: string | null;
  description: string | null;
  published_at: string | null;
  days_since_publish: number | null;
  stale: boolean;
  n_models: number;
  has_readme: boolean;
  health: number | null;
  status: string | null;
  alerts: string[];
};

export type Model = {
  repo: string;
  id: string;
  name: string | null;
  project: string | null;
  battlefield: string | null;
  status: string | null;
  version: string | null;
  type: string | null;
  algorithm: string | null;
  framework: string | null;
  owner: string | null;
  description: string | null;
  metrics: Record<string, number | string>;
  features: unknown[];
  fields: { target?: unknown; frequency?: unknown; trained_at?: unknown; mlflow?: unknown };
  other_fields: Record<string, unknown>;
  has_model_card: boolean;
  has_lineage: boolean;
  lineage_source: string | null;
  tech_status: string;
  health: number | null;
  alerts: string[];
};

export type Catalog = { repos: Repo[]; models: Model[]; stale_days: number; generated_at: string };
export type Edge = { repo: string; model: string; phase: string; src: string; dst: string | null; final: boolean; confidence: string };
export type Doc = { path: string; model: string | null; type: "readme" | "metadata" | "lineage" | "technical"; size: number };
export type DocContent = { path: string; content: string; sha: string };

const memo = new Map<string, Promise<unknown>>();

function get<T>(url: string): Promise<T> {
  if (!memo.has(url)) {
    const p = fetch(url).then(async (res) => {
      if (!res.ok) throw new Error(res.status === 404 ? "no está publicado" : `la API respondió ${res.status}`);
      return res.json();
    });
    p.catch(() => memo.delete(url)); // un error no queda guardado: el próximo intento vuelve a pedir
    memo.set(url, p);
  }
  return memo.get(url) as Promise<T>;
}

export const urls = {
  catalog: "/api/catalogo",
  lineage: "/api/linaje",
  docs: (repo: string) => `/api/repos/${encodeURIComponent(repo)}/docs`,
  doc: (repo: string, path: string) => `/api/doc?${new URLSearchParams({ repo, path })}`,
};

/** Lee ``url`` (o nada si es ``null``) y devuelve ``{data, error}``. */
export function useApi<T>(url: string | null): { data: T | null; error: string | null } {
  const [state, setState] = useState<{ url: string | null; data: T | null; error: string | null }>({ url: null, data: null, error: null });
  useEffect(() => {
    if (!url) return;
    let alive = true;
    get<T>(url).then(
      (data) => alive && setState({ url, data, error: null }),
      (e: Error) => alive && setState({ url, data: null, error: e.message }),
    );
    return () => { alive = false; };
  }, [url]);
  return state.url === url ? state : { data: null, error: null };
}
