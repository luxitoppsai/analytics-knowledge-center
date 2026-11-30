// Página de modelo: pestañas Ficha, Linaje y Documentación técnica, con URL compartible (maqueta aprobada).
import { useState } from "react";
import { type Catalog, type Doc, type Edge, type Model, urls, useApi } from "./api";
import { LineageGraph } from "./LineageGraph";
import { DocView, Empty } from "./Markdown";
import { Alerts, Crumbs, Glow, NotFound, RepoButton, Tabs } from "./Proyecto";
import { modelHref, projectHref, type ModelTab } from "./route";
import { BfTag, healthColor, statusInfo, StatusDot } from "./ui";

const PHASES = ["build_universe", "make_dataset", "make_features", "process_model"];

const show = (v: unknown): string =>
  v === undefined || v === null || v === "" ? "—"
  : typeof v === "object" ? Object.values(v as object).map(String).join(" · ")
  : String(v);

export function Modelo({ cat, repo: repoName, model, tab, file, lineage }: {
  cat: Catalog; repo: string; model: string; tab: ModelTab; file: string | null; lineage: Edge[] | null;
}) {
  const r = cat.repos.find((x) => x.repo === repoName);
  const m = cat.models.find((x) => x.repo === repoName && x.id === model);
  const docs = useApi<Doc[]>(r ? urls.docs(r.repo) : null).data;
  if (!r || !m) return <NotFound what={`El modelo ${model} de ${repoName}`} />;
  const siblings = cat.models.filter((x) => x.repo === r.repo);
  const own = (docs ?? []).filter((d) => d.model === m.id);

  return (
    <div className="page">
      <Crumbs items={[["Proyectos", "#/"], [r.project ?? r.repo, projectHref(r.repo)], [m.id, null]]} />
      <section className="panel hero" style={{ gap: 20 }}>
        <Glow bf={r.battlefield} />
        <div className="hero-top">
          <div style={{ display: "flex", flexDirection: "column", gap: 10, minWidth: 0 }}>
            <span style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
              <BfTag bf={m.battlefield} />
              <span className="status-pill"><StatusDot status={m.status} />{statusInfo(m.status).label}</span>
            </span>
            <h1 className="mono" style={{ margin: 0, fontSize: 28, fontWeight: 500, wordBreak: "break-word" }}>{m.id}</h1>
            <span className="muted" style={{ fontSize: 16 }}>{[m.name, m.version && `v${m.version}`, m.algorithm].filter(Boolean).join(" · ") || "Sin ficha"}</span>
          </div>
          <RepoButton url={`${r.url}/tree/HEAD/docs/${encodeURIComponent(m.id)}`} label="Abrir en el repo" />
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", position: "relative" }}>
          <span className="lbl" style={{ marginRight: 4 }}>Modelos del proyecto</span>
          {siblings.map((s) => (
            <a key={s.id} className="pill mono" aria-pressed={s.id === m.id} href={modelHref(r.repo, s.id, tab)} style={{ fontSize: 12, textDecoration: "none" }}>
              <StatusDot status={s.status} size={7} />{s.id}
            </a>
          ))}
        </div>
      </section>
      <Tabs tabs={[["ficha", "Ficha del modelo"], ["linaje", "Linaje"], ["tecnica", "Documentación técnica"]]} value={tab} hrefOf={(t) => modelHref(r.repo, m.id, t)} />
      <Alerts alerts={m.alerts} />
      {tab === "ficha" && <Ficha m={m} project={r.project} owner={m.owner ?? r.owner} />}
      {tab === "linaje" && <Linaje cat={cat} m={m} lineage={lineage} docs={docs} lineageDoc={own.find((d) => d.type === "lineage")} />}
      {tab === "tecnica" && <Tecnica m={m} docs={docs} tech={own.filter((d) => d.type === "technical")} file={file} />}
    </div>
  );
}

function Ficha({ m, project, owner }: { m: Model; project: string | null; owner: string | null }) {
  if (!m.has_model_card)
    return <Empty>Este modelo no tiene una ficha válida (metadata_model.json). El detalle está en las alertas de arriba.</Empty>;
  const metrics = Object.entries(m.metrics);
  const fields: [string, unknown][] = [
    ["Proyecto", m.project ?? project], ["Battlefield", m.battlefield], ["Owner", owner], ["Tipo", m.type],
    ["Algoritmo", m.algorithm], ["Framework", m.framework], ["Target", m.fields.target], ["Frecuencia", m.fields.frequency],
    ["Entrenado", typeof m.fields.trained_at === "string" ? m.fields.trained_at.slice(0, 10) : m.fields.trained_at], ["MLflow", m.fields.mlflow],
  ];
  const health = Math.round(m.health ?? 0);
  const checks: [boolean, boolean, string, string][] = [
    [m.has_model_card, false, "Ficha del modelo", "metadata_model.json"],
    [m.has_lineage, false, "Linaje", m.lineage_source ?? "falta"],
    [m.tech_status === "completa", m.tech_status === "incompleta", "Doc. técnica", m.tech_status],
  ];
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: 20, alignItems: "flex-start" }}>
      <div style={{ flex: "999 1 480px", minWidth: 0, display: "flex", flexDirection: "column", gap: 20 }}>
        <div className="panel" style={{ padding: 24, display: "flex", flexDirection: "column", gap: 10 }}>
          <span className="lbl">Propósito</span>
          <p style={{ margin: 0, fontSize: 17, lineHeight: 1.6 }}>{m.description ?? "La ficha no declara una descripción."}</p>
        </div>
        <div className="stats">
          {metrics.length ? metrics.map(([k, v]) => (
            <div key={k} className="panel" style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: 6 }}>
              <span className="lbl">{k}</span><span className="hd" style={{ fontSize: 34, fontWeight: 600 }}>{String(v)}</span>
            </div>
          )) : <div className="empty-dashed" style={{ padding: "18px 20px", textAlign: "left" }}>Sin métricas declaradas en metadata_model.json.</div>}
        </div>
        {m.features.length > 0 && (
          <div className="panel" style={{ padding: "20px 24px", display: "flex", flexDirection: "column", gap: 12 }}>
            <span className="lbl">Features</span>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>{m.features.map((f, i) => <span key={i} className="mono chip">{show(f)}</span>)}</div>
          </div>
        )}
        {Object.keys(m.other_fields).length > 0 && (
          <div className="panel" style={{ padding: "20px 24px", display: "flex", flexDirection: "column", gap: 10 }}>
            <span className="lbl">Otros campos (fuera del contrato)</span>
            {Object.entries(m.other_fields).map(([k, v]) => <span key={k} style={{ fontSize: 14 }}><span className="mono muted" style={{ fontSize: 12 }}>{k}</span> · {show(v)}</span>)}
          </div>
        )}
      </div>
      <div style={{ flex: "1 1 280px", display: "flex", flexDirection: "column", gap: 20 }}>
        <div className="panel" style={{ padding: "8px 0" }}>
          {fields.map(([k, v]) => <div key={k} className="field"><span className="muted">{k}</span><span style={{ textAlign: "right" }}>{show(v)}</span></div>)}
        </div>
        <div className="panel" style={{ padding: 20, display: "flex", flexDirection: "column", gap: 12 }}>
          <span style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span className="lbl">Documentación</span><span className="hd" style={{ fontSize: 20, fontWeight: 600 }}>{health}%</span>
          </span>
          <span className="bar" style={{ width: "100%" }}><span style={{ width: `${health}%`, background: healthColor(health) }} /></span>
          {checks.map(([ok, partial, label, note]) => (
            <span key={label} style={{ display: "flex", alignItems: "center", gap: 10, fontSize: 14 }}>
              <span className={"check" + (partial ? " partial" : ok ? " ok" : "")}>{partial ? "!" : ok ? "✓" : "–"}</span>
              {label}<span className="muted" style={{ marginLeft: "auto", fontSize: 12 }}>{note}</span>
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}

function Linaje({ cat, m, lineage, docs, lineageDoc }: { cat: Catalog; m: Model; lineage: Edge[] | null; docs: Doc[] | null; lineageDoc?: Doc }) {
  const [sel, setSel] = useState<string | null>(null);
  if (!lineage || !docs) return <div className="muted">Cargando linaje…</div>;
  const items = lineage.filter((e) => e.repo === m.repo && e.model === m.id);
  const original = lineageDoc && (
    <details className="panel" style={{ padding: "16px 24px" }} open={!items.length || m.lineage_source === "inferido"}>
      <summary style={{ cursor: "pointer", fontWeight: 600 }}>Documento original ({lineageDoc.path.split("/").pop()})</summary>
      <DocView repo={m.repo} path={lineageDoc.path} docs={docs} empty="El documento de linaje no está publicado." />
    </details>
  );
  if (!items.length)
    return <>{<Empty>Este modelo no tiene linaje publicado{lineageDoc ? " que se pueda leer: abajo está el documento tal como viene" : ""}.</Empty>}{original}</>;
  const phases = [...PHASES.filter((p) => items.some((e) => e.phase === p)), ...new Set(items.map((e) => e.phase).filter((p) => !PHASES.includes(p)))];
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      <LineageGraph cat={cat} all={lineage} items={items} collapse={false} sel={sel} onSelect={setSel}
        caption={`Fases build_universe → make_dataset → make_features → process_model de ${m.id}. Confianza: ${m.lineage_source ?? "—"}.`} />
      <div className="panel table">
        <div className="phase-row lbl"><span>Fase</span><span>Tablas que consume</span><span>Tabla que produce</span></div>
        {phases.map((p) => {
          const es = items.filter((e) => e.phase === p);
          // Inferido: el indexador une cada fase con la salida final porque no conoce las intermedias.
          const guessed = m.lineage_source === "inferido" && p !== "process_model" && es.every((e) => e.final);
          const out = guessed ? null : es.find((e) => e.dst)?.dst;
          return (
            <div key={p} className="phase-row">
              <span className="mono" style={{ fontSize: 13, fontWeight: 500 }}>{p}</span>
              <span style={{ display: "flex", flexDirection: "column", gap: 4 }}>{es.map((e) => <span key={e.src} className="mono" style={{ fontSize: 12 }}>{e.src}</span>)}</span>
              <span className="mono" style={{ fontSize: 12, color: out ? undefined : "var(--warnText)" }}>{out ?? (guessed ? "no declarada (el linaje inferido solo conoce la salida final)" : "no declarada")}</span>
            </div>
          );
        })}
      </div>
      {original}
    </div>
  );
}

function Tecnica({ m, docs, tech, file }: { m: Model; docs: Doc[] | null; tech: Doc[]; file: string | null }) {
  if (!docs) return <div className="muted">Cargando documentos…</div>;
  if (!tech.length) return <Empty>Este modelo no tiene documentación técnica publicada.</Empty>;
  const name = (d: Doc) => d.path.split("/").pop()!;
  const cur = tech.find((d) => name(d) === file) ?? tech.find((d) => name(d) === "index.md") ?? tech[0];
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: 20, alignItems: "flex-start" }}>
      <nav aria-label="Documentos técnicos" className="panel" style={{ flex: "1 1 220px", padding: 10, display: "flex", flexDirection: "column", gap: 4 }}>
        <span className="lbl" style={{ padding: "8px 10px" }}>technical/</span>
        {tech.map((d) => (
          <a key={d.path} className="mono tech-link" aria-current={d === cur ? "page" : undefined} href={modelHref(m.repo, m.id, "tecnica", name(d))}>{name(d)}</a>
        ))}
      </nav>
      <article className="panel" style={{ flex: "999 1 520px", minWidth: 0, padding: 28 }}>
        {file && name(cur) !== file && <div className="badge" style={{ display: "inline-block", marginBottom: 12 }}>{file} no está publicado; se muestra {name(cur)}.</div>}
        <DocView repo={m.repo} path={cur.path} docs={docs} empty="El documento no está publicado." />
      </article>
    </div>
  );
}
