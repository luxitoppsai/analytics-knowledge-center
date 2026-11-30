import { describe, expect, it } from "vitest";
import type { Doc, Edge } from "./api";
import { graphEdges, layout, noOutputId, reach, tableInfo } from "./graph";
import { linkTarget, resolvePath } from "./links";
import { href, parseHash } from "./route";

const e = (model: string, phase: string, src: string, dst: string | null, final = false): Edge =>
  ({ repo: "r", model, phase, src, dst, final, confidence: "declarado" });

const fuga = [
  e("m1", "build_universe", "p.c.clientes", "s.x.universo"),
  e("m1", "make_dataset", "s.x.universo", "s.x.dataset"),
  e("m1", "make_dataset", "p.c.trx", "s.x.dataset"),
  e("m1", "process_model", "s.x.dataset", "p.r.score", true),
];
const consumidor = [e("m2", "build_universe", "p.r.score", "p.r.recupera", true)];

describe("grafo de linaje", () => {
  it("detallado dibuja cada fase; resumido solo fuentes → salida", () => {
    expect(graphEdges(fuga, false)).toHaveLength(4);
    expect(graphEdges(fuga, true)).toEqual([{ a: "p.c.clientes", b: "p.r.score" }, { a: "p.c.trx", b: "p.r.score" }]);
  });

  it("sin salida declarada usa un nodo propio del modelo", () => {
    const sin = [e("m3", "build_universe", "tmp_universo", null), e("m3", "make_dataset", "p.c.contactos", null)];
    const id = noOutputId("r", "m3");
    expect(graphEdges(sin, true).map((x) => x.b)).toEqual([id, id]);
    expect(tableInfo(sin).get(id)?.kind).toBe("sin_salida");
  });

  it("el tipo de tabla sale de todas las aristas: un resultado que otro consume sigue siendo resultado", () => {
    const info = tableInfo([...fuga, ...consumidor]);
    expect(info.get("p.r.score")).toMatchObject({ kind: "salida", writer: { model: "m1" } });
    expect(info.get("s.x.dataset")?.kind).toBe("intermedia");
    expect(info.get("p.c.clientes")?.kind).toBe("fuente");
  });

  it("capas por profundidad y alcance aguas arriba y abajo", () => {
    const g = layout(graphEdges([...fuga, ...consumidor], false));
    const x = Object.fromEntries(g.nodes.map((n) => [n.id, n.x]));
    expect(x["p.c.clientes"]).toBeLessThan(x["s.x.universo"]);
    expect(x["p.r.score"]).toBeLessThan(x["p.r.recupera"]);
    expect([...reach("p.r.score", g.preds)].sort()).toEqual(["p.c.clientes", "p.c.trx", "s.x.dataset", "s.x.universo"]);
    expect([...reach("s.x.dataset", g.succs)].sort()).toEqual(["p.r.recupera", "p.r.score"]);
  });

  it("un ciclo en los datos no cuelga el layout", () => {
    expect(layout([{ a: "a", b: "b" }, { a: "b", b: "a" }]).nodes).toHaveLength(2);
  });
});

describe("enlaces de documentos", () => {
  const docs: Doc[] = [
    { path: "README.md", model: null, type: "readme", size: 1 },
    { path: "docs/m 1/technical/pipeline.md", model: "m 1", type: "technical", size: 1 },
  ];
  it("resuelve rutas relativas", () => {
    expect(resolvePath("docs/m/technical/index.md", "pipeline.md")).toBe("docs/m/technical/pipeline.md");
    expect(resolvePath("docs/m/technical/index.md", "../lineage/lineage.md#x")).toBe("docs/m/lineage/lineage.md");
    expect(resolvePath("README.md", "https://x.y/z")).toBeNull();
  });
  it("lleva a la ruta de la App o marca el enlace como roto", () => {
    expect(linkTarget("r", "docs/m 1/technical/index.md", "pipeline.md", docs)).toEqual({ kind: "interno", href: "#/p/r/m/m%201/tecnica/pipeline.md" });
    expect(linkTarget("r", "docs/m 1/technical/index.md", "features.md", docs)).toEqual({ kind: "roto" });
    expect(linkTarget("r", "README.md", "https://github.com", docs).kind).toBe("externo");
  });
});

describe("rutas", () => {
  it("ida y vuelta, con espacios en el modelo", () => {
    for (const h of ["#/p/coaa-x/m/Modelo%20Cobranza/tecnica/pipeline.md", "#/p/coaa-x/readme", "#/linaje?sel=a.b.c&det=1&bf=an_riesgo", "#/modelos"]) {
      expect(href(parseHash(h))).toBe(h);
    }
    expect(parseHash("#/p/coaa-x")).toEqual({ view: "proyecto", repo: "coaa-x", tab: "modelos" });
    expect(parseHash("#/cualquier-cosa")).toEqual({ view: "proyectos" });
  });
});
