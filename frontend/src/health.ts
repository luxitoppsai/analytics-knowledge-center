// Resumen de salud de la documentación: todo sale del catálogo, sin llamadas extra a la API.
import type { Catalog, Model, Repo } from "./api";
import { BATTLEFIELDS } from "./ui";

export type BfRow = {
  bf: string; projects: number; models: number; production: number; health: number;
  noCard: number; noLineage: number; noTech: number;
};
export type HealthSummary = {
  health: number; models: number; withCard: number; withLineage: number; declared: number; techComplete: number; stale: number;
  byBf: BfRow[]; toFix: Model[]; badRepos: Repo[];
};

const avg = (xs: number[]) => (xs.length ? Math.round(xs.reduce((a, b) => a + b, 0) / xs.length) : 0);

/** Repos del battlefield ``bf`` (o todos) y sus modelos. Un repo sin battlefield válido cuenta como «sin asignar». */
function scope(cat: Catalog, bf: string) {
  const repos = cat.repos.filter((r) => bf === "Todos" || (r.battlefield ?? "sin asignar") === bf);
  const names = new Set(repos.map((r) => r.repo));
  return { repos, models: cat.models.filter((m) => names.has(m.repo)) };
}

function row(cat: Catalog, bf: string): BfRow {
  const { repos, models } = scope(cat, bf);
  return {
    bf, projects: repos.length, models: models.length, production: models.filter((m) => m.status === "produccion").length,
    health: avg(repos.map((r) => r.health ?? 0)), noCard: models.filter((m) => !m.has_model_card).length,
    noLineage: models.filter((m) => !m.has_lineage).length, noTech: models.filter((m) => m.tech_status !== "completa").length,
  };
}

export function summarize(cat: Catalog, bf: string): HealthSummary {
  const { repos, models } = scope(cat, bf);
  const bfs = [...BATTLEFIELDS, ...(cat.repos.some((r) => !r.battlefield) ? ["sin asignar"] : [])];
  // Los repos con alertas propias (no solo las que suman las de sus modelos).
  const ownAlerts = (r: Repo) => r.alerts.some((a) => !/^.+: \d+ alertas?\.$/.test(a));
  return {
    health: avg(repos.map((r) => r.health ?? 0)),
    models: models.length,
    withCard: models.filter((m) => m.has_model_card).length,
    withLineage: models.filter((m) => m.has_lineage).length,
    declared: models.filter((m) => m.lineage_source === "declarado").length,
    techComplete: models.filter((m) => m.tech_status === "completa").length,
    stale: repos.filter((r) => r.stale).length,
    byBf: bfs.map((b) => row(cat, b)),
    toFix: models
      .filter((m) => (m.health ?? 0) < 100)
      .sort((a, b) => Number(b.status === "produccion") - Number(a.status === "produccion") || (a.health ?? 0) - (b.health ?? 0) || a.id.localeCompare(b.id)),
    badRepos: repos.filter((r) => r.stale || !r.has_readme || ownAlerts(r)),
  };
}
