// Tipos de /api/catalogo (app/kc_app/data.py: build_catalog).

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
  metrics: Record<string, number | string>;
  has_model_card: boolean;
  has_lineage: boolean;
  lineage_source: string | null;
  tech_status: string;
  health: number | null;
  alerts: string[];
};

export type Catalog = { repos: Repo[]; models: Model[]; stale_days: number; generated_at: string };

export async function fetchCatalog(): Promise<Catalog> {
  const res = await fetch("/api/catalogo");
  if (!res.ok) throw new Error(`El índice respondió ${res.status}`);
  return res.json();
}
