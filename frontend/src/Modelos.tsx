// Vista Modelos: tabla de todos los modelos de todos los proyectos.
import type { Catalog, Model } from "./api";
import type { Filters } from "./App";
import { modelHref } from "./route";
import { BATTLEFIELDS, BfTag, Pills, SearchBox, STATUS_FILTERS, statusInfo, StatusDot } from "./ui";

const firstMetric = (m: Model) => {
  const [k, v] = Object.entries(m.metrics)[0] ?? [];
  return k === undefined ? "—" : `${k.toUpperCase()} ${v}`;
};

export function Modelos({ cat, f, set }: { cat: Catalog; f: Filters; set: (p: Partial<Filters>) => void }) {
  const repos = new Map(cat.repos.map((r) => [r.repo, r]));
  const q = f.q.trim().toLowerCase();
  const rows = cat.models.filter((m) => {
    const r = repos.get(m.repo);
    const bf = r?.battlefield ?? m.battlefield;
    return (f.bf === "Todos" || bf === f.bf)
      && (f.status === "Todos" || statusInfo(m.status).key === f.status)
      && (!q || [m.id, m.name, r?.project, m.repo].some((x) => (x ?? "").toLowerCase().includes(q)));
  });

  return (
    <>
      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        <h1 className="hd" style={{ margin: 0, fontSize: 34, fontWeight: 600 }}>Modelos</h1>
        <span className="muted" style={{ fontSize: 15 }}>Todos los modelos documentados, de todos los proyectos.</span>
      </div>
      <div className="pills" style={{ gap: 12 }}>
        <SearchBox value={f.q} onChange={(v) => set({ q: v })} placeholder="Buscar modelo o proyecto" />
        <Pills mono options={["Todos", ...BATTLEFIELDS] as const} value={f.bf} onPick={(bf) => set({ bf })} />
      </div>
      <Pills options={STATUS_FILTERS} value={f.status} onPick={(status) => set({ status })} />

      <div className="panel table">
        <div className="grid-row lbl">
          <span>Modelo</span><span>Proyecto</span><span>Battlefield</span><span>Estado</span>
          <span>Versión</span><span>Algoritmo</span><span>Métrica</span><span>Doc.</span>
        </div>
        {rows.map((m) => {
          const r = repos.get(m.repo);
          return (
            <a key={m.repo + "/" + m.id} className="grid-row body" href={modelHref(m.repo, m.id)} title={m.alerts.join("\n") || undefined}>
              <span style={{ display: "flex", flexDirection: "column", gap: 3, minWidth: 0 }}>
                <span className="mono ell" style={{ fontSize: 13, fontWeight: 500 }}>{m.id}</span>
                <span className="ell muted" style={{ fontSize: 12 }}>{m.name ?? "—"}</span>
              </span>
              <span className="ell" style={{ fontSize: 14 }}>{r?.project ?? m.repo}</span>
              <span><BfTag bf={r?.battlefield ?? m.battlefield} /></span>
              <span><span className="status-pill"><StatusDot status={m.status} />{statusInfo(m.status).label}</span></span>
              <span className="mono" style={{ fontSize: 13 }}>{m.version ?? "—"}</span>
              <span className="ell" style={{ fontSize: 14 }}>{m.algorithm ?? "—"}</span>
              <span style={{ fontSize: 14 }}>{firstMetric(m)}</span>
              <span style={{ fontSize: 13, fontWeight: 600 }}>{Math.round(m.health ?? 0)}%</span>
            </a>
          );
        })}
        {rows.length === 0 && <div className="empty">Ningún modelo coincide con los filtros.</div>}
      </div>
    </>
  );
}
