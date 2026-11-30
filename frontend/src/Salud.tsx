// Salud de la documentación (RFC §6.5): responde G1 (producción y documentación incompleta) y G2 (repos con problemas).
import type { Catalog } from "./api";
import { summarize } from "./health";
import { Empty } from "./Markdown";
import { href, modelHref, projectHref } from "./route";
import { ago, BATTLEFIELDS, BfTag, healthColor, plural, statusInfo, StatusDot } from "./ui";

const pct = (n: number, d: number) => (d ? `${Math.round((100 * n) / d)}%` : "—");

function Bar({ value }: { value: number }) {
  return (
    <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
      <span className="bar"><span style={{ width: `${value}%`, background: healthColor(value) }} /></span>
      <span style={{ fontSize: 13, fontWeight: 600 }}>{value}%</span>
    </span>
  );
}

export function Salud({ cat, bf }: { cat: Catalog; bf: string }) {
  const s = summarize(cat, bf);
  const go = (b: string) => href({ view: "salud", bf: b });
  const kpis: [string, string, string][] = [
    ["Salud media", `${s.health}%`, plural(cat.repos.length, "proyecto", "proyectos")],
    ["Con ficha válida", pct(s.withCard, s.models), `${s.withCard} de ${s.models} modelos`],
    ["Con linaje", pct(s.withLineage, s.models), `${s.declared} declarados, ${s.withLineage - s.declared} inferidos`],
    ["Doc. técnica completa", pct(s.techComplete, s.models), `${s.techComplete} de ${s.models} modelos`],
    ["Desactualizados", String(s.stale), `más de ${cat.stale_days} días sin publicar`],
  ];
  const missing = (ok: boolean, partial: boolean, label: string) => (
    <span className={"doc-badge" + (partial ? " partial" : ok ? " ok" : " missing")}>{label}</span>
  );

  return (
    <div className="page">
      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        <h1 className="hd" style={{ margin: 0, fontSize: 34, fontWeight: 600 }}>Salud de la documentación</h1>
        <span className="muted" style={{ fontSize: 15 }}>Qué está en producción, qué falta documentar y qué repos dejaron de publicar.</span>
      </div>
      <div className="pills">
        {(["Todos", ...BATTLEFIELDS] as string[]).map((b) => (
          <a key={b} className="pill mono" aria-pressed={bf === b} href={go(b)} style={{ textDecoration: "none" }}>{b}</a>
        ))}
      </div>
      <div className="stats">
        {kpis.map(([l, v, sub]) => (
          <div key={l} className="panel" style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: 6 }}>
            <span className="lbl">{l}</span>
            <span className="hd" style={{ fontSize: 30, fontWeight: 600 }}>{v}</span>
            <span className="muted" style={{ fontSize: 12 }}>{sub}</span>
          </div>
        ))}
      </div>

      <section style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <h2 className="hd" style={{ margin: 0, fontSize: 20, fontWeight: 600 }}>Por battlefield</h2>
        <div className="panel table">
          <div className="bf-row lbl"><span>Battlefield</span><span>Proyectos</span><span>Modelos</span><span>En producción</span><span>Salud media</span><span>Sin ficha</span><span>Sin linaje</span><span>Técnica incompleta</span></div>
          {s.byBf.map((r) => (
            <a key={r.bf} className="bf-row body" href={go(r.bf)} aria-current={bf === r.bf ? "true" : undefined}>
              <span><BfTag bf={r.bf === "sin asignar" ? null : r.bf} /></span>
              <span>{r.projects}</span><span>{r.models}</span><span>{r.production}</span>
              <span>{r.projects ? <Bar value={r.health} /> : <span className="muted">—</span>}</span>
              <span className={r.noCard ? "warn" : "muted"}>{r.noCard}</span>
              <span className={r.noLineage ? "warn" : "muted"}>{r.noLineage}</span>
              <span className={r.noTech ? "warn" : "muted"}>{r.noTech}</span>
            </a>
          ))}
        </div>
      </section>

      <section style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <h2 className="hd" style={{ margin: 0, fontSize: 20, fontWeight: 600 }}>Qué arreglar primero</h2>
        <span className="muted" style={{ fontSize: 14 }}>Modelos con documentación incompleta: primero los que están en producción, después la peor salud.</span>
        {s.toFix.length ? (
          <div className="panel table">
            <div className="fix-row lbl"><span>Modelo</span><span>Proyecto</span><span>Estado</span><span>Salud</span><span>Documentos</span><span>Alertas</span></div>
            {s.toFix.map((m) => (
              <a key={m.repo + "/" + m.id} className="fix-row body" href={modelHref(m.repo, m.id)} title={m.alerts.join("\n") || undefined}>
                <span className="mono ell" style={{ fontSize: 13, fontWeight: 500 }}>{m.id}</span>
                <span className="ell" style={{ fontSize: 14 }}>{cat.repos.find((r) => r.repo === m.repo)?.project ?? m.repo}</span>
                <span><span className="status-pill"><StatusDot status={m.status} />{statusInfo(m.status).label}</span></span>
                <span><Bar value={Math.round(m.health ?? 0)} /></span>
                <span style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  {missing(m.has_model_card, false, "Ficha")}
                  {missing(m.has_lineage, m.lineage_source === "inferido", "Linaje")}
                  {missing(m.tech_status === "completa", m.tech_status === "incompleta", "Técnica")}
                </span>
                <span className={m.alerts.length ? "warn" : "muted"} style={{ fontSize: 13 }}>{m.alerts.length}</span>
              </a>
            ))}
          </div>
        ) : <Empty>Todos los modelos de este alcance tienen la documentación completa.</Empty>}
      </section>

      <section style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <h2 className="hd" style={{ margin: 0, fontSize: 20, fontWeight: 600 }}>Repos con problemas</h2>
        {s.badRepos.length ? (
          <div className="cards">
            {s.badRepos.map((r) => (
              <a key={r.repo} className="pcard" href={projectHref(r.repo)}>
                <span style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                  <span className="hd" style={{ fontSize: 17, fontWeight: 600 }}>{r.project ?? r.repo}</span>
                  {r.stale && <span className="badge line">Desactualizado</span>}
                </span>
                <span className="mono muted" style={{ fontSize: 12 }}>{r.repo} · publicado {ago(r.days_since_publish)}</span>
                <span style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 13 }}>
                  {r.alerts.filter((a) => !/^.+: \d+ alertas?\.$/.test(a)).map((a, i) => <span key={i}>· {a}</span>)}
                </span>
              </a>
            ))}
          </div>
        ) : <Empty>Ningún repo está desactualizado, sin README ni con alertas propias.</Empty>}
      </section>
    </div>
  );
}
