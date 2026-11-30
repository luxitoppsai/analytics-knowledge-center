// Grafo de linaje: el algoritmo de la maqueta aprobada (capas por profundidad + baricentro).
import type { Edge } from "./api";

export type Kind = "fuente" | "intermedia" | "salida" | "sin_salida";
export type Writer = { repo: string; model: string; phase: string; final: boolean };
export type NodeInfo = { kind: Kind; writer: Writer | null };
export type GraphEdge = { a: string; b: string };
export type Graph = {
  nodes: { id: string; x: number; y: number }[];
  edges: GraphEdge[];
  preds: Map<string, string[]>;
  succs: Map<string, string[]>;
  width: number;
  height: number;
  lastX: number;
};

export const NODE_W = 236, NODE_H = 54;
const COL = 320, ROW = 70, PAD = 28, TOP = 40;

/** Nodo para un modelo cuyo linaje no declara la tabla de salida. */
export const noOutputId = (repo: string, model: string) => `∅ ${repo}/${model}`;
export const isNoOutput = (id: string) => id.startsWith("∅ ");

/**
 * Tipo de cada tabla y quién la escribe, calculado con **todas** las aristas, para que una tabla se
 * vea igual en el linaje global, en el del proyecto y en el del modelo.
 */
export function tableInfo(all: Edge[]): Map<string, NodeInfo> {
  const info = new Map<string, NodeInfo>();
  for (const e of all) {
    if (!info.has(e.src)) info.set(e.src, { kind: "fuente", writer: null });
    const dst = e.dst ?? noOutputId(e.repo, e.model);
    const writer = { repo: e.repo, model: e.model, phase: e.phase, final: e.final };
    const cur = info.get(dst);
    const kind: Kind = e.dst === null ? "sin_salida" : e.final ? "salida" : "intermedia";
    // Un resultado final gana sobre un uso intermedio de la misma tabla.
    if (!cur || cur.kind === "fuente" || (kind === "salida" && cur.kind !== "salida")) info.set(dst, { kind, writer });
  }
  return info;
}

/** Aristas a dibujar: todas las fases (detallado) o fuentes → salida de cada modelo (resumido). */
export function graphEdges(items: Edge[], collapse: boolean): GraphEdge[] {
  const out = new Map<string, GraphEdge>();
  const add = (a: string, b: string) => out.set(a + "\u0000" + b, { a, b });
  if (!collapse) {
    for (const e of items) add(e.src, e.dst ?? noOutputId(e.repo, e.model));
    return [...out.values()];
  }
  const byModel = new Map<string, Edge[]>();
  for (const e of items) {
    const k = e.repo + "\u0000" + e.model;
    byModel.set(k, [...(byModel.get(k) ?? []), e]);
  }
  for (const es of byModel.values()) {
    const produced = new Set(es.map((e) => e.dst).filter((d): d is string => d !== null));
    const fin = es.find((e) => e.final && e.dst)?.dst ?? noOutputId(es[0].repo, es[0].model);
    for (const e of es) if (!produced.has(e.src)) add(e.src, fin);
  }
  return [...out.values()];
}

/** Ubica los nodos en capas (columna = profundidad) y ordena cada capa por baricentro. */
export function layout(edges: GraphEdge[]): Graph {
  const preds = new Map<string, string[]>(), succs = new Map<string, string[]>(), nodes = new Set<string>();
  for (const { a, b } of edges) {
    nodes.add(a); nodes.add(b);
    succs.set(a, [...(succs.get(a) ?? []), b]);
    preds.set(b, [...(preds.get(b) ?? []), a]);
  }
  const rank = new Map<string, number>();
  const rk = (n: string): number => {
    if (rank.has(n)) return rank.get(n)!;
    rank.set(n, 0); // corta ciclos (datos mal declarados)
    const ps = preds.get(n) ?? [];
    const r = ps.length ? 1 + Math.max(...ps.map(rk)) : 0;
    rank.set(n, r);
    return r;
  };
  nodes.forEach(rk);
  // Las fuentes se acercan a la primera tabla que alimentan.
  for (const n of nodes) {
    const ss = succs.get(n) ?? [];
    if (!(preds.get(n) ?? []).length && ss.length) rank.set(n, Math.max(0, Math.min(...ss.map((x) => rank.get(x)!)) - 1));
  }
  const maxR = Math.max(0, ...rank.values());
  const layers: string[][] = Array.from({ length: maxR + 1 }, (_, r) => [...nodes].filter((n) => rank.get(n) === r).sort());
  const pos = new Map<string, number>();
  const setPos = () => layers.forEach((l) => l.forEach((n, i) => pos.set(n, i)));
  setPos();
  const bary = (n: string, nb: Map<string, string[]>) => {
    const xs = (nb.get(n) ?? []).map((x) => pos.get(x)!);
    return xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : pos.get(n)!;
  };
  for (let k = 0; k < 4; k++) {
    if (k % 2 === 0) for (let r = 1; r <= maxR; r++) { layers[r].sort((a, b) => bary(a, preds) - bary(b, preds)); setPos(); }
    else for (let r = maxR - 1; r >= 0; r--) { layers[r].sort((a, b) => bary(a, succs) - bary(b, succs)); setPos(); }
  }
  const maxC = Math.max(1, ...layers.map((l) => l.length));
  const placed = layers.flatMap((l, r) => {
    const off = ((maxC - l.length) * ROW) / 2;
    return l.map((id, i) => ({ id, x: PAD + r * COL, y: TOP + off + i * ROW }));
  });
  return {
    nodes: placed, edges, preds, succs, lastX: PAD + maxR * COL,
    width: PAD * 2 + maxR * COL + NODE_W, height: TOP + PAD + maxC * ROW - (ROW - NODE_H),
  };
}

/** Todo lo alcanzable desde ``start`` siguiendo ``nb`` (aguas arriba con preds, abajo con succs). */
export function reach(start: string, nb: Map<string, string[]>): Set<string> {
  const seen = new Set<string>(), stack = [start];
  while (stack.length) for (const x of nb.get(stack.pop()!) ?? []) if (!seen.has(x)) { seen.add(x); stack.push(x); }
  return seen;
}

/** Nombre corto: sin catálogo; en sandbox, solo la tabla. */
export function shortName(t: string): string {
  if (isNoOutput(t)) return "salida no declarada";
  const p = t.split(".");
  return p.length === 3 ? (p[0] === "analytics_sandbox" ? p[2] : `${p[1]}.${p[2]}`) : t;
}
