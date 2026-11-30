// Búsqueda global (RFC §6.5): nombres del catálogo y texto de todos los documentos publicados (G3 y G4).
import { useState } from "react";
import { type Catalog, useApi } from "./api";
import { docHref } from "./links";
import { Empty } from "./Markdown";
import { href, modelHref, projectHref } from "./route";
import { BfTag } from "./ui";

export type Hit = { repo: string; path: string; model: string | null; type: "readme" | "metadata" | "lineage" | "technical"; count: number; snippet: string };

const TYPE_LABEL = { readme: "README", metadata: "Ficha", lineage: "Linaje", technical: "Doc. técnica" };

/** Resalta ``q`` en ``text`` sin distinguir mayúsculas. */
function Highlight({ text, q }: { text: string; q: string }) {
  const parts = text.split(new RegExp(`(${q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")})`, "i"));
  return <>{parts.map((p, i) => (i % 2 ? <mark key={i}>{p}</mark> : p))}</>;
}

export function Buscar({ cat, q }: { cat: Catalog; q: string }) {
  const [text, setText] = useState(q);
  const term = q.trim();
  const ok = term.length >= 3;
  const { data: hits, error } = useApi<Hit[]>(ok ? `/api/buscar?${new URLSearchParams({ q: term })}` : null);
  const low = term.toLowerCase();
  const repos = ok ? cat.repos.filter((r) => [r.repo, r.project, r.description].some((x) => (x ?? "").toLowerCase().includes(low))) : [];
  const models = ok ? cat.models.filter((m) => [m.id, m.name, m.description].some((x) => (x ?? "").toLowerCase().includes(low))) : [];
  const project = (repo: string) => cat.repos.find((r) => r.repo === repo)?.project ?? repo;

  return (
    <div className="page">
      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        <h1 className="hd" style={{ margin: 0, fontSize: 34, fontWeight: 600 }}>Búsqueda</h1>
        <span className="muted" style={{ fontSize: 15 }}>En nombres de proyectos y modelos, y en el texto de todos los documentos: tablas, features, funciones.</span>
      </div>
      <form onSubmit={(e) => { e.preventDefault(); location.hash = href({ view: "buscar", q: text.trim() }); }} style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
        <label className="search" style={{ maxWidth: 620 }}>
          <span className="sr">Buscar</span>
          <input autoFocus value={text} onChange={(e) => setText(e.target.value)} placeholder="Ej.: hm_trx_mensual, antiguedad_meses, process_model" />
        </label>
        <button className="btn primary" type="submit">Buscar</button>
      </form>

      {!term ? null : !ok ? <Empty>Escribe al menos 3 caracteres.</Empty> : (
        <>
          {(repos.length > 0 || models.length > 0) && (
            <section style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              <span className="lbl">Proyectos y modelos</span>
              <div className="pills">
                {repos.map((r) => <a key={r.repo} className="pill" href={projectHref(r.repo)} style={{ textDecoration: "none" }}><BfTag bf={r.battlefield} />{r.project ?? r.repo}</a>)}
                {models.map((m) => <a key={m.repo + m.id} className="pill mono" href={modelHref(m.repo, m.id)} style={{ textDecoration: "none" }}>{m.id}</a>)}
              </div>
            </section>
          )}
          <section style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <span className="lbl">Documentos {hits ? `(${hits.length}${hits.length === 200 ? "+" : ""})` : ""}</span>
            {error ? <div className="error">No se pudo buscar: {error}.</div>
              : !hits ? <div className="muted">Buscando en los documentos…</div>
              : !hits.length ? <Empty>Ningún documento contiene «{term}».</Empty>
              : hits.map((h) => (
                <a key={h.repo + h.path} className="panel hit" href={docHref(h.repo, { path: h.path, model: h.model, type: h.type, size: 0 })}>
                  <span style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
                    <span className="doc-badge ok">{TYPE_LABEL[h.type]}</span>
                    <span className="mono" style={{ fontSize: 13, fontWeight: 500 }}>{h.model ?? "README"}</span>
                    <span className="muted" style={{ fontSize: 13 }}>{project(h.repo)}</span>
                    <span className="muted" style={{ marginLeft: "auto", fontSize: 12 }}>{h.count} {h.count === 1 ? "aparición" : "apariciones"}</span>
                  </span>
                  <span className="mono muted" style={{ fontSize: 12 }}>{h.path}</span>
                  <span style={{ fontSize: 14, lineHeight: 1.55 }}><Highlight text={h.snippet} q={term} /></span>
                </a>
              ))}
          </section>
        </>
      )}
    </div>
  );
}
