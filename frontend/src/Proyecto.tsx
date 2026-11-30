// Página de proyecto: cabecera, alertas y pestañas Modelos, Linaje del proyecto y README (maqueta aprobada).
import { type Catalog, type Doc, type Edge, type Model, type Repo, urls, useApi } from "./api";
import { LineageGraph } from "./LineageGraph";
import { DocView, Empty } from "./Markdown";
import { modelHref, projectHref, type ProjectTab } from "./route";
import { ago, bfColor, BfTag, plural, statusInfo, StatusDot } from "./ui";
import { useState } from "react";

export const firstMetric = (m: Model): [string, string] | null => {
  const [k, v] = Object.entries(m.metrics)[0] ?? [];
  return k === undefined ? null : [k.toUpperCase(), String(v)];
};

export function Crumbs({ items }: { items: [string, string | null][] }) {
  return (
    <nav aria-label="Ruta" style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 13, color: "var(--muted)", flexWrap: "wrap" }}>
      {items.map(([label, to], i) => (
        <span key={i} style={{ display: "contents" }}>
          {i > 0 && <span>/</span>}
          {to ? <a className="crumb" href={to}>{label}</a> : <span style={{ color: "var(--text)" }}>{label}</span>}
        </span>
      ))}
    </nav>
  );
}

export function Tabs<T extends string>({ tabs, value, hrefOf }: { tabs: [T, string][]; value: T; hrefOf: (t: T) => string }) {
  return (
    <div role="tablist" className="tabs">
      {tabs.map(([k, label]) => <a key={k} role="tab" className="tab" aria-selected={value === k} href={hrefOf(k)}>{label}</a>)}
    </div>
  );
}

export function Alerts({ title, alerts }: { title?: string; alerts: string[] }) {
  if (!alerts.length) return null;
  return (
    <div className="alerts">
      {title && <strong style={{ fontSize: 14, color: "var(--warnText)" }}>{title}</strong>}
      {alerts.map((a, i) => <span key={i} style={{ fontSize: 14 }}>· {a}</span>)}
    </div>
  );
}

export const Glow = ({ bf }: { bf: string | null }) => (
  <span aria-hidden="true" style={{ position: "absolute", right: -120, top: -160, width: 420, height: 420, borderRadius: "50%", pointerEvents: "none", background: `radial-gradient(circle, ${bfColor(bf)}22, transparent 70%)` }} />
);

export const RepoButton = ({ url, label, primary }: { url: string; label: string; primary?: boolean }) => (
  <a className={primary ? "btn primary" : "btn"} href={url} target="_blank" rel="noreferrer">{label} ↗</a>
);

export function NotFound({ what }: { what: string }) {
  return <Empty>{what} no está en el índice. Puede que se haya renombrado o que aún no se publique. <a href="#/">Volver a proyectos</a></Empty>;
}

export function Proyecto({ cat, repo: name, tab, lineage }: { cat: Catalog; repo: string; tab: ProjectTab; lineage: Edge[] | null }) {
  const r = cat.repos.find((x) => x.repo === name);
  const docs = useApi<Doc[]>(r ? urls.docs(r.repo) : null).data;
  if (!r) return <NotFound what={`El repo ${name}`} />;
  const models = cat.models.filter((m) => m.repo === r.repo);
  const stats = [["Modelos", models.length], ["En producción", models.filter((m) => m.status === "produccion").length],
    ["Salud de doc.", `${Math.round(r.health ?? 0)}%`], ["Última publicación", ago(r.days_since_publish)]];

  return (
    <div className="page">
      <Crumbs items={[["Proyectos", "#/"], [r.project ?? r.repo, null]]} />
      <section className="panel hero">
        <Glow bf={r.battlefield} />
        <div className="hero-top">
          <div style={{ display: "flex", flexDirection: "column", gap: 10, maxWidth: 760 }}>
            <span><BfTag bf={r.battlefield} /></span>
            <h1 className="hd" style={{ margin: 0, fontSize: 36, fontWeight: 600, lineHeight: 1.15 }}>{r.project ?? r.repo}</h1>
            <span className="muted" style={{ fontSize: 16, lineHeight: 1.5 }}>{r.description ?? "Sin descripción."}</span>
            <span className="muted" style={{ display: "flex", flexWrap: "wrap", gap: 14, fontSize: 13 }}>
              <span className="mono">{r.repo}</span>
              <span>Owner: <strong style={{ color: "var(--text)", fontWeight: 600 }}>{r.owner ?? "sin declarar"}</strong></span>
            </span>
          </div>
          <RepoButton url={r.url} label="Abrir repo" primary />
        </div>
        <div className="stats">
          {stats.map(([l, v]) => <div key={l} className="stat"><span className="lbl">{l}</span><span className="hd" style={{ fontSize: 24, fontWeight: 600 }}>{v}</span></div>)}
        </div>
      </section>
      <Alerts title={plural(r.alerts.length, "alerta de documentación", "alertas de documentación")} alerts={r.alerts} />
      <Tabs tabs={[["modelos", "Modelos"], ["linaje", "Linaje del proyecto"], ["readme", "README"]]} value={tab} hrefOf={(t) => projectHref(r.repo, t)} />
      {tab === "modelos" && (
        models.length ? <div className="cards">{models.map((m) => <ModelCard key={m.id} m={m} />)}</div>
        : <Empty>Este repo no tiene modelos publicados en docs/.</Empty>
      )}
      {tab === "linaje" && <ProjectLineage cat={cat} repo={r} lineage={lineage} />}
      {tab === "readme" && (
        <article className="panel" style={{ padding: 32, maxWidth: 860 }}>
          {r.has_readme ? (docs ? <DocView repo={r.repo} path="README.md" docs={docs} empty="Este repo no tiene README publicado." /> : <div className="muted">Cargando…</div>)
            : <Empty>Este repo no tiene README publicado.</Empty>}
        </article>
      )}
    </div>
  );
}

function ProjectLineage({ cat, repo, lineage }: { cat: Catalog; repo: Repo; lineage: Edge[] | null }) {
  const [sel, setSel] = useState<string | null>(null);
  if (!lineage) return <div className="muted">Cargando linaje…</div>;
  const items = lineage.filter((e) => e.repo === repo.repo);
  const n = new Set(items.map((e) => e.model)).size;
  return <LineageGraph cat={cat} all={lineage} items={items} collapse={false} sel={sel} onSelect={setSel}
    caption={`Linaje de ${plural(n, "modelo", "modelos")} de ${repo.project ?? repo.repo} con documentación de linaje, fase por fase.`} />;
}

function DocBadge({ ok, partial, label }: { ok: boolean; partial?: boolean; label: string }) {
  return <span className={"doc-badge" + (partial ? " partial" : ok ? " ok" : " missing")}>{label}</span>;
}

function ModelCard({ m }: { m: Model }) {
  const fm = firstMetric(m);
  return (
    <a className="pcard" href={modelHref(m.repo, m.id)}>
      <span style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
        <span className="status-pill"><StatusDot status={m.status} />{statusInfo(m.status).label}</span>
        {m.version && <span className="mono muted" style={{ fontSize: 12 }}>v{m.version}</span>}
      </span>
      <span style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
        <span className="mono ell" style={{ fontSize: 15, fontWeight: 500 }}>{m.id}</span>
        <span className="muted" style={{ fontSize: 14 }}>{m.name ?? "Sin nombre declarado"}</span>
      </span>
      <span style={{ display: "flex", alignItems: "baseline", gap: 10 }}>
        <span className="hd" style={{ fontSize: 30, fontWeight: 600 }}>{fm ? fm[1] : "—"}</span>
        <span className="muted" style={{ fontSize: 13 }}>{fm ? fm[0] : "sin métricas"}{m.algorithm ? ` · ${m.algorithm}` : ""}</span>
      </span>
      <span className="card-foot" style={{ flexWrap: "wrap", gap: 6 }}>
        <DocBadge ok={m.has_model_card} label="Ficha" />
        <DocBadge ok={m.has_lineage} label="Linaje" />
        <DocBadge ok={m.tech_status === "completa"} partial={m.tech_status === "incompleta"} label="Técnica" />
        <span style={{ marginLeft: "auto" }}>Doc. {Math.round(m.health ?? 0)}%</span>
      </span>
    </a>
  );
}
