// Linaje global: todas las tablas de todos los modelos, resumido o detallado, con filtro y selección en la URL.
import { useState } from "react";
import type { Catalog, Edge } from "./api";
import { LineageGraph } from "./LineageGraph";
import { href } from "./route";
import { BATTLEFIELDS, SearchBox } from "./ui";

type State = { sel: string | null; det: boolean; bf: string };

export function LinajeGlobal({ cat, lineage, state }: { cat: Catalog; lineage: Edge[] | null; state: State }) {
  const [q, setQ] = useState("");
  const go = (p: Partial<State>) => { location.hash = href({ view: "linaje", ...state, ...p }); };
  const bfOf = new Map(cat.repos.map((r) => [r.repo, r.battlefield]));
  const items = (lineage ?? []).filter((e) => state.bf === "Todos" || bfOf.get(e.repo) === state.bf);

  return (
    <div className="page" style={{ gap: 18 }}>
      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        <h1 className="hd" style={{ margin: 0, fontSize: 34, fontWeight: 600 }}>Linaje global</h1>
        <span className="muted" style={{ fontSize: 15 }}>
          Cómo fluyen las tablas entre todos los modelos registrados: de las fuentes a las tablas de resultado, y qué modelos consumen el resultado de otros.
        </span>
      </div>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
        {(["Todos", ...BATTLEFIELDS] as string[]).map((b) => (
          <button key={b} className="pill mono" aria-pressed={state.bf === b} onClick={() => go({ bf: b, sel: null })}>{b}</button>
        ))}
        <button className="pill" aria-pressed={state.det} onClick={() => go({ det: !state.det, sel: null })}>Mostrar tablas intermedias</button>
        <div style={{ flex: "1 1 220px", maxWidth: 340 }}><SearchBox value={q} onChange={setQ} placeholder="Resaltar tabla" /></div>
      </div>
      {!lineage ? <div className="muted">Cargando linaje…</div> : (
        <LineageGraph cat={cat} all={lineage} items={items} collapse={!state.det} sel={state.sel} onSelect={(sel) => go({ sel })} highlight={q} global
          caption={state.det ? "Vista detallada: cada fase del pipeline con sus tablas intermedias."
            : "Vista resumida: fuentes → tabla de resultado de cada modelo. Activa «Mostrar tablas intermedias» para ver cada fase."} />
      )}
    </div>
  );
}
