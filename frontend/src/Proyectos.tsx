// Vista Proyectos: indicadores, tiles por battlefield, filtros y cards (maqueta aprobada).
import type { Catalog, Model, Repo } from "./api";
import type { Filters } from "./App";
import { ago, BATTLEFIELDS, bfColor, BfTag, healthColor, matches, Pills, plural, SearchBox, STATUS_FILTERS, statusInfo, StatusDot } from "./ui";

export function Proyectos({ cat, f, set }: { cat: Catalog; f: Filters; set: (p: Partial<Filters>) => void }) {
  const modelsOf = (r: Repo) => cat.models.filter((m) => m.repo === r.repo);
  const prod = cat.models.filter((m) => m.status === "produccion").length;
  const healths = cat.repos.map((r) => r.health ?? 0);
  const avg = healths.length ? Math.round(healths.reduce((a, b) => a + b, 0) / healths.length) : 0;
  const kpis = [[cat.repos.length, "proyectos"], [cat.models.length, "modelos"], [prod, "en producción"], [`${avg}%`, "salud media de doc."]];

  const shown = cat.repos.filter((r) => {
    const ms = modelsOf(r);
    return (f.bf === "Todos" || r.battlefield === f.bf) && matches(f.q, r, ms)
      && (f.status === "Todos" || ms.some((m) => statusInfo(m.status).key === f.status))
      && (!f.onlyAlerts || r.alerts.length > 0);
  });

  return (
    <>
      <div className="page-head">
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <h1 className="hd">Proyectos</h1>
          <span className="muted" style={{ fontSize: 15 }}>Documentación de los repos coaa-* de Data y Analytics.</span>
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 28 }}>
          {kpis.map(([v, l]) => (
            <div key={l} style={{ display: "flex", flexDirection: "column", gap: 2 }}>
              <span className="hd" style={{ fontSize: 28, fontWeight: 600 }}>{v}</span>
              <span className="muted" style={{ fontSize: 12 }}>{l}</span>
            </div>
          ))}
        </div>
      </div>

      <div className="tiles">
        {(["Todos", ...BATTLEFIELDS] as const).map((b) => {
          const rs = b === "Todos" ? cat.repos : cat.repos.filter((r) => r.battlefield === b);
          const nm = rs.reduce((a, r) => a + modelsOf(r).length, 0);
          return (
            <button key={b} className="tile" aria-pressed={f.bf === b} onClick={() => set({ bf: b })}>
              <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <span style={{ width: 10, height: 10, borderRadius: 3, background: b === "Todos" ? "var(--muted)" : bfColor(b) }} />
                <span className="mono" style={{ fontSize: 13, fontWeight: 500 }}>{b}</span>
              </span>
              <span className="muted" style={{ fontSize: 12 }}>{plural(rs.length, "proyecto", "proyectos")} · {plural(nm, "modelo", "modelos")}</span>
            </button>
          );
        })}
      </div>

      <div className="toolbar">
        <SearchBox value={f.q} onChange={(q) => set({ q })} placeholder="Buscar proyecto, repo o modelo" />
        <div className="pills">
          <Pills options={STATUS_FILTERS} value={f.status} onPick={(status) => set({ status })} />
          <button className="pill" aria-pressed={f.onlyAlerts} onClick={() => set({ onlyAlerts: !f.onlyAlerts })}>Con alertas</button>
        </div>
      </div>

      {shown.length ? (
        <div className="cards">{shown.map((r) => <Card key={r.repo} repo={r} models={modelsOf(r)} />)}</div>
      ) : (
        <div className="panel empty">
          {cat.repos.length ? "Ningún proyecto coincide con los filtros." : "Todavía no hay repos publicados en el índice."}
        </div>
      )}
    </>
  );
}

function Card({ repo: r, models }: { repo: Repo; models: Model[] }) {
  // Grupos por estado, en el orden de la maqueta: catálogo primero, luego fuera de catálogo y sin estado.
  const groups = new Map<string, Model[]>();
  for (const m of models) {
    const k = statusInfo(m.status).filled ? m.status! : m.status ? "otro" : "none";
    groups.set(k, [...(groups.get(k) ?? []), m]);
  }
  const order = ["produccion", "desarrollo", "retirado", "otro", "none"].filter((k) => groups.has(k)).map((k) => groups.get(k)!);
  const health = Math.round(r.health ?? 0);

  // Hasta la fase 3 (página de proyecto) la card abre el repo.
  return (
    <a className="pcard" href={r.url} target="_blank" rel="noreferrer" title={r.alerts.join("\n") || undefined}>
      <span style={{ display: "flex", alignItems: "center", gap: 8, justifyContent: "space-between" }}>
        <BfTag bf={r.battlefield} />
        <span style={{ display: "flex", gap: 6 }}>
          {r.stale && <span className="badge line">Desactualizado</span>}
          {r.alerts.length > 0 && <span className="badge">{plural(r.alerts.length, "alerta", "alertas")}</span>}
        </span>
      </span>
      <span style={{ display: "flex", flexDirection: "column", gap: 4 }}>
        <span className="hd" style={{ fontSize: 20, fontWeight: 600, lineHeight: 1.25 }}>{r.project ?? r.repo}</span>
        <span className="mono muted" style={{ fontSize: 12 }}>{r.repo}</span>
      </span>
      <span className="clamp2 muted" style={{ fontSize: 14, lineHeight: 1.5, minHeight: 42 }}>{r.description ?? "Sin descripción."}</span>
      <span style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <span style={{ display: "flex", gap: 3, height: 6 }}>
          {order.map((g) => {
            const s = statusInfo(g[0].status);
            return (
              <span key={s.label} title={`${g.length} · ${s.label}`}
                style={{ flex: `${g.length} 1 0`, borderRadius: 99, boxSizing: "border-box", ...(s.filled ? { background: s.color } : { border: `1.5px solid ${s.color}` }) }} />
            );
          })}
        </span>
        <span className="muted" style={{ display: "flex", flexWrap: "wrap", gap: 12, fontSize: 12 }}>
          {order.map((g) => (
            <span key={g[0].id} style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              <StatusDot status={g[0].status} size={7} />
              {g.length} {statusInfo(g[0].status).label.toLowerCase()}
            </span>
          ))}
        </span>
      </span>
      <span className="card-foot">
        <span style={{ display: "flex", alignItems: "center", gap: 8, flex: 1 }}>
          <span className="bar"><span style={{ width: `${health}%`, background: healthColor(health) }} /></span>
          <span>Doc. {health}%</span>
        </span>
        <span>{plural(models.length, "modelo", "modelos")}</span>
        <span>{ago(r.days_since_publish)}</span>
      </span>
    </a>
  );
}
