// Grafo de linaje con panel de detalle (maqueta aprobada). Sirve al linaje global, de proyecto y de modelo.
import { useEffect, useMemo, useRef } from "react";
import type { Catalog, Edge } from "./api";
import { graphEdges, isNoOutput, layout, NODE_H, NODE_W, noOutputId, reach, shortName, tableInfo, type Writer } from "./graph";
import { href, modelHref } from "./route";
import { bfColor, plural } from "./ui";

type Props = {
  cat: Catalog;
  all: Edge[]; // todas las aristas: definen el tipo de cada tabla y quién la escribe o la consume
  items: Edge[]; // las que se dibujan
  collapse: boolean;
  sel: string | null;
  onSelect: (t: string | null) => void;
  highlight?: string;
  global?: boolean;
  caption: string;
};

const KIND_LABEL = { fuente: "Tabla fuente", intermedia: "Tabla intermedia", salida: "Tabla de resultado", sin_salida: "Salida no declarada" };

export function LineageGraph({ cat, all, items, collapse, sel, onSelect, highlight = "", global = false, caption }: Props) {
  const info = useMemo(() => tableInfo(all), [all]);
  const g = useMemo(() => layout(graphEdges(items, collapse)), [items, collapse]);
  const repos = useMemo(() => new Map(cat.repos.map((r) => [r.repo, r])), [cat]);
  const project = (repo: string) => repos.get(repo)?.project ?? repo;
  const xy = new Map(g.nodes.map((n) => [n.id, n]));
  const selected = sel && xy.has(sel) ? sel : null;
  const up = selected ? reach(selected, g.preds) : new Set<string>();
  const down = selected ? reach(selected, g.succs) : new Set<string>();
  const inPath = (n: string) => !selected || n === selected || up.has(n) || down.has(n);
  const edgeOn = (a: string, b: string) =>
    !!selected && (((b === selected || up.has(b)) && up.has(a)) || ((a === selected || down.has(a)) && down.has(b)));
  const q = highlight.trim().toLowerCase();
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => { // la tabla elegida (por ejemplo, desde un enlace) queda a la vista
    if (selected) box.current?.querySelector(`[data-id="${CSS.escape(selected)}"]`)?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [selected]);
  const nModels = new Set(items.map((e) => e.repo + "/" + e.model)).size;
  const nOut = g.nodes.filter((n) => info.get(n.id)?.kind === "salida").length;

  if (!items.length) return <div className="empty-dashed">No hay linaje publicado para mostrar.</div>;

  return (
    <section style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 16, alignItems: "center", justifyContent: "space-between" }}>
        <span className="muted" style={{ fontSize: 14 }}>{caption}</span>
        <span className="muted" style={{ display: "flex", flexWrap: "wrap", gap: 16, fontSize: 12 }}>
          <Legend style={{ background: "var(--panel)", border: "1px solid var(--line2)" }}>Fuente</Legend>
          <Legend style={{ border: "1px dashed var(--muted)" }}>Intermedia</Legend>
          <Legend style={{ background: "var(--accentSoft)", border: "1px solid var(--accent)" }}>Resultado de un modelo (color de su battlefield)</Legend>
        </span>
      </div>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 16, alignItems: "flex-start" }}>
        <div ref={box} className="graph" style={{ flex: "999 1 620px", minWidth: 0, maxHeight: 680 }}>
          <div style={{ position: "relative", width: g.width, height: g.height }}>
            {g.edges.map(({ a, b }) => {
              const p = xy.get(a)!, r = xy.get(b)!;
              const x1 = p.x + NODE_W, y1 = p.y + NODE_H / 2, x2 = r.x - 1, y2 = r.y + NODE_H / 2;
              const top = Math.min(y1, y2) - 6, w = Math.max(8, x2 - x1), h = Math.abs(y2 - y1) + 12;
              const sy = y1 - top, ey = y2 - top, mx = w / 2;
              const on = edgeOn(a, b), col = on ? "var(--accent)" : "var(--edge)";
              return (
                <svg key={a + "→" + b} aria-hidden="true" width={w} height={h} viewBox={`0 0 ${w} ${h}`}
                  style={{ position: "absolute", left: x1, top, overflow: "visible", pointerEvents: "none", opacity: selected && !on ? 0.18 : 1 }}>
                  <path d={`M 0 ${sy} C ${mx} ${sy}, ${mx} ${ey}, ${w - 7} ${ey}`} style={{ fill: "none", stroke: col, strokeWidth: on ? 2.4 : 1.5 }} />
                  <path d={`M ${w - 8} ${ey - 4.5} L ${w} ${ey} L ${w - 8} ${ey + 4.5} Z`} style={{ fill: col }} />
                </svg>
              );
            })}
            <span className="lbl" style={{ position: "absolute", left: 28, top: 14 }}>origen</span>
            {g.lastX > 28 && <span className="lbl" style={{ position: "absolute", left: g.lastX, top: 14 }}>resultado</span>}
            {g.nodes.map((n) => {
              const it = info.get(n.id) ?? { kind: "fuente" as const, writer: null };
              const c = it.writer ? bfColor(repos.get(it.writer.repo)?.battlefield ?? null) : "#94A3B8";
              const look =
                it.kind === "salida" ? { background: c + "12", border: `1px solid ${c}` }
                : it.kind === "fuente" ? { background: "var(--panel)", border: "1px solid var(--line2)" }
                : { background: "var(--bg2)", border: `1px dashed ${it.kind === "sin_salida" ? "var(--warnLine)" : "var(--muted)"}` };
              const ring = n.id === selected ? "0 0 0 3px var(--accent)" : q && n.id.toLowerCase().includes(q) ? "0 0 0 3px var(--accentSoft), 0 0 0 1px var(--accent)" : undefined;
              const w = it.writer;
              const sub = it.kind === "salida" ? `resultado · ${w!.model}` : it.kind === "intermedia" ? `${w!.phase} · ${w!.model}`
                : it.kind === "sin_salida" ? w!.model : n.id.split(".").length === 3 ? `fuente · ${n.id.split(".")[1]}` : "fuente · sin nombre completo";
              return (
                <button key={n.id} data-id={n.id} className="node" title={n.id} aria-pressed={n.id === selected}
                  onClick={() => onSelect(n.id === selected ? null : n.id)}
                  style={{ left: n.x, top: n.y, width: NODE_W, height: NODE_H, ...look, boxShadow: ring, opacity: inPath(n.id) ? 1 : 0.22 }}>
                  <span className="mono ell" style={{ fontSize: 12, fontWeight: 500, width: "100%" }}>{shortName(n.id)}</span>
                  <span className="ell muted" style={{ fontSize: 11, width: "100%" }}>{sub}</span>
                </button>
              );
            })}
          </div>
        </div>
        <aside className="panel" style={{ flex: "1 1 280px", padding: 20, display: "flex", flexDirection: "column", gap: 16 }}>
          {selected ? (
            <Detail table={selected} kind={info.get(selected)?.kind ?? "fuente"} up={up.size} down={down.size} all={all} project={project} global={global} />
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              <span className="hd" style={{ fontSize: 17, fontWeight: 600 }}>
                {plural(g.nodes.length, "tabla", "tablas")} · {plural(nModels, "modelo", "modelos")} · {plural(nOut, "tabla de resultado", "tablas de resultado")}
              </span>
              <span className="muted" style={{ fontSize: 14, lineHeight: 1.55 }}>Selecciona una tabla para ver de dónde viene, a qué alimenta y qué modelos la escriben o la consumen.</span>
              <span className="muted" style={{ fontSize: 12 }}>
                {global ? "Las tablas de resultado que consume otro modelo muestran dependencias entre proyectos." : "Para ver las dependencias con otros proyectos, abre el linaje global."}
              </span>
            </div>
          )}
        </aside>
      </div>
    </section>
  );
}

function Legend({ style, children }: { style: React.CSSProperties; children: string }) {
  return <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}><span style={{ width: 18, height: 12, borderRadius: 4, boxSizing: "border-box", ...style }} />{children}</span>;
}

function Detail({ table, kind, up, down, all, project, global }: {
  table: string; kind: keyof typeof KIND_LABEL; up: number; down: number; all: Edge[]; project: (r: string) => string; global: boolean;
}) {
  const uniq = (ws: Writer[]) => [...new Map(ws.map((w) => [`${w.repo}/${w.model}/${w.phase}`, w])).values()];
  const writers = uniq(all.filter((e) => (e.dst ?? noOutputId(e.repo, e.model)) === table));
  const readers = uniq(all.filter((e) => e.src === table));
  const list = (ws: Writer[]) => ws.map((w) => (
    <a key={`${w.repo}/${w.model}/${w.phase}`} className="who" href={modelHref(w.repo, w.model, "linaje")}>
      <span className="mono" style={{ fontSize: 13, color: "var(--accent)" }}>{w.model}</span>
      <span className="muted" style={{ fontSize: 12 }}>{project(w.repo)} · {w.phase}</span>
    </a>
  ));
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <span className="kind">{KIND_LABEL[kind]}</span>
        <span className="mono" style={{ fontSize: 14, fontWeight: 500, wordBreak: "break-all" }}>{isNoOutput(table) ? "El linaje no declara la tabla de salida." : table}</span>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 10 }}>
        <div className="mini"><span className="lbl">Aguas arriba</span><div className="hd" style={{ fontSize: 22, fontWeight: 600 }}>{up}</div></div>
        <div className="mini"><span className="lbl">Aguas abajo</span><div className="hd" style={{ fontSize: 22, fontWeight: 600 }}>{down}</div></div>
      </div>
      {writers.length > 0 && <div className="who-list"><span className="lbl">La escribe</span>{list(writers)}</div>}
      {readers.length > 0 && <div className="who-list"><span className="lbl">La consumen ({readers.length})</span>{list(readers)}</div>}
      {!isNoOutput(table) && table.split(".").length !== 3 && <span style={{ fontSize: 13, color: "var(--warnText)" }}>No tiene nombre completo catalogo.schema.tabla.</span>}
      {!global && !isNoOutput(table) && (
        <a className="pill" style={{ justifyContent: "center", textDecoration: "none" }} href={href({ view: "linaje", sel: table, det: kind === "intermedia", bf: "Todos" })}>
          Ver en el linaje global
        </a>
      )}
    </div>
  );
}
