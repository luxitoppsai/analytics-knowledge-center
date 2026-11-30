// Rutas compartibles por hash (RFC §6.4). Cada segmento va codificado: hay modelos con espacios.

export type ProjectTab = "modelos" | "linaje" | "readme";
export type ModelTab = "ficha" | "linaje" | "tecnica";
export type Route =
  | { view: "proyectos" }
  | { view: "modelos" }
  | { view: "linaje"; sel: string | null; det: boolean; bf: string }
  | { view: "salud"; bf: string }
  | { view: "buscar"; q: string }
  | { view: "proyecto"; repo: string; tab: ProjectTab }
  | { view: "modelo"; repo: string; model: string; tab: ModelTab; file: string | null };

const PROJECT_TABS: ProjectTab[] = ["modelos", "linaje", "readme"];
const MODEL_TABS: ModelTab[] = ["ficha", "linaje", "tecnica"];
const pick = <T extends string>(v: string | undefined, all: T[]): T => (all.includes(v as T) ? (v as T) : all[0]);

export function parseHash(hash: string): Route {
  const [path, qs = ""] = hash.replace(/^#/, "").split("?");
  const seg = path.split("/").filter(Boolean).map(decodeURIComponent);
  if (seg[0] === "modelos") return { view: "modelos" };
  if (seg[0] === "salud") return { view: "salud", bf: new URLSearchParams(qs).get("bf") ?? "Todos" };
  if (seg[0] === "buscar") return { view: "buscar", q: new URLSearchParams(qs).get("q") ?? "" };
  if (seg[0] === "linaje") {
    const q = new URLSearchParams(qs);
    return { view: "linaje", sel: q.get("sel"), det: q.get("det") === "1", bf: q.get("bf") ?? "Todos" };
  }
  if (seg[0] === "p" && seg[1]) {
    if (seg[2] === "m" && seg[3]) {
      const tab = pick(seg[4], MODEL_TABS);
      return { view: "modelo", repo: seg[1], model: seg[3], tab, file: tab === "tecnica" ? (seg[5] ?? null) : null };
    }
    return { view: "proyecto", repo: seg[1], tab: pick(seg[2], PROJECT_TABS) };
  }
  return { view: "proyectos" };
}

export function href(r: Route): string {
  const e = encodeURIComponent;
  switch (r.view) {
    case "proyectos": return "#/";
    case "modelos": return "#/modelos";
    case "linaje": {
      const q = new URLSearchParams();
      if (r.sel) q.set("sel", r.sel);
      if (r.det) q.set("det", "1");
      if (r.bf !== "Todos") q.set("bf", r.bf);
      const s = q.toString();
      return "#/linaje" + (s ? "?" + s : "");
    }
    case "salud": return "#/salud" + (r.bf !== "Todos" ? "?" + new URLSearchParams({ bf: r.bf }) : "");
    case "buscar": return "#/buscar" + (r.q ? "?" + new URLSearchParams({ q: r.q }) : "");
    case "proyecto": return `#/p/${e(r.repo)}/${r.tab}`;
    case "modelo": return `#/p/${e(r.repo)}/m/${e(r.model)}/${r.tab}` + (r.file ? "/" + e(r.file) : "");
  }
}

export const projectHref = (repo: string, tab: ProjectTab = "modelos") => href({ view: "proyecto", repo, tab });
export const modelHref = (repo: string, model: string, tab: ModelTab = "ficha", file: string | null = null) =>
  href({ view: "modelo", repo, model, tab, file });
