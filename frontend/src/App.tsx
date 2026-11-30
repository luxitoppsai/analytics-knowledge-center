// Estructura de la App: barra lateral, rutas por hash (route.ts) y carga del catálogo y del linaje.
import { useEffect, useState } from "react";
import { type Catalog, type Edge, urls, useApi } from "./api";
import { Buscar } from "./Buscar";
import { LinajeGlobal } from "./LinajeGlobal";
import { Modelo } from "./Modelo";
import { Modelos } from "./Modelos";
import { Proyecto } from "./Proyecto";
import { Proyectos } from "./Proyectos";
import { Salud } from "./Salud";
import { parseHash } from "./route";
import { BATTLEFIELDS, bfColor, type StatusFilter } from "./ui";

export type Filters = { bf: "Todos" | (typeof BATTLEFIELDS)[number]; status: StatusFilter; q: string; onlyAlerts: boolean };

export function App() {
  const { data: cat, error } = useApi<Catalog>(urls.catalog);
  const [route, setRoute] = useState(() => parseHash(location.hash));
  const needsLineage = route.view === "linaje" || ((route.view === "proyecto" || route.view === "modelo") && route.tab === "linaje");
  const [refreshing, setRefreshing] = useState(false);
  const refresh = async () => { // vacía la caché de la App y vuelve a leer el índice (RFC §6.5)
    setRefreshing(true);
    await fetch("/api/refrescar", { method: "POST" });
    location.reload();
  };
  const lineage = useApi<Edge[]>(needsLineage ? urls.lineage : null);
  const [f, setF] = useState<Filters>({ bf: "Todos", status: "Todos", q: "", onlyAlerts: false });
  const set = (p: Partial<Filters>) => setF((prev) => ({ ...prev, ...p }));

  useEffect(() => {
    const onHash = () => {
      const next = parseHash(location.hash);
      setRoute((prev) => {
        if (prev.view !== next.view || ("repo" in prev && "repo" in next && prev.repo !== next.repo)) window.scrollTo(0, 0);
        return next;
      });
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const nav = [
    { key: "proyectos", href: "#/", label: "Proyectos", count: cat?.repos.length, icon: <path d="M3 3h7.5v7.5H3zM13.5 3H21v7.5h-7.5zM3 13.5h7.5V21H3zM13.5 13.5H21V21h-7.5z" /> },
    { key: "modelos", href: "#/modelos", label: "Modelos", count: cat?.models.length, icon: <path d="M4 6h16M4 12h16M4 18h10" /> },
    { key: "linaje", href: "#/linaje", label: "Linaje global", count: undefined, icon: <><circle cx="5" cy="6" r="2" /><circle cx="5" cy="18" r="2" /><circle cx="19" cy="12" r="2" /><path d="M7 6c5 0 6 6 10 6M7 18c5 0 6-6 10-6" /></> },
    { key: "salud", href: "#/salud", label: "Salud de la doc.", count: undefined, icon: <path d="M3 12h4l3-8 4 16 3-8h4" /> },
    { key: "buscar", href: "#/buscar", label: "Búsqueda", count: undefined, icon: <><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></> },
  ];
  const section = route.view === "proyecto" || route.view === "modelo" ? "proyectos" : route.view;

  return (
    <div className="layout">
      <aside className="side">
        <a className="brand" href="#/">
          <span className="brand-logo">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="var(--accentInk)" strokeWidth="2" aria-hidden="true">
              <circle cx="5" cy="6" r="2.2" /><circle cx="5" cy="18" r="2.2" /><circle cx="19" cy="12" r="2.2" />
              <path d="M7 6.5c5 0 6 5.5 10 5.5M7 17.5c5 0 6-5.5 10-5.5" />
            </svg>
          </span>
          <span style={{ display: "flex", flexDirection: "column" }}>
            <span className="hd" style={{ fontSize: 16, fontWeight: 700 }}>Knowledge Center</span>
            <span className="muted" style={{ fontSize: 12 }}>Analytics · coaa-*</span>
          </span>
        </a>
        <nav aria-label="Secciones" style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          {nav.map((n) => (
            <a key={n.key} className="navbtn" href={n.href} aria-current={section === n.key ? "page" : undefined}>
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">{n.icon}</svg>
              <span>{n.label}</span>
              <span className="count">{n.count ?? ""}</span>
            </a>
          ))}
        </nav>
        <div style={{ display: "flex", flexDirection: "column", gap: 10, padding: "0 6px" }}>
          <span className="lbl">Battlefields</span>
          {BATTLEFIELDS.map((b) => (
            <span key={b} style={{ display: "flex", alignItems: "center", gap: 10, fontSize: 13 }}>
              <span style={{ width: 10, height: 10, borderRadius: 3, background: bfColor(b) }} />
              <span className="mono">{b}</span>
              <span className="muted" style={{ marginLeft: "auto", fontSize: 12 }}>{cat ? cat.repos.filter((r) => r.battlefield === b).length : ""}</span>
            </span>
          ))}
        </div>
        <span className="muted" style={{ marginTop: "auto", padding: "0 6px", fontSize: 12 }}>
          Se actualiza con cada push a main.
          {cat && <> Índice leído {new Date(cat.generated_at).toLocaleString("es")}.</>}
          <button className="pill" style={{ marginTop: 10, width: "100%", justifyContent: "center" }} onClick={refresh} disabled={refreshing}>
            {refreshing ? "Actualizando…" : "Actualizar ahora"}
          </button>
        </span>
      </aside>

      <main className="main">
        {error ? (
          <div className="error">No se pudo cargar el índice: {error}. Reintenta en unos minutos; si sigue, revisa los logs de la App.</div>
        ) : !cat ? (
          <div className="panel empty">Cargando el índice…</div>
        ) : route.view === "modelos" ? (
          <Modelos cat={cat} f={f} set={set} />
        ) : route.view === "salud" ? (
          <Salud cat={cat} bf={route.bf} />
        ) : route.view === "buscar" ? (
          <Buscar key={route.q} cat={cat} q={route.q} />
        ) : route.view === "linaje" ? (
          <LinajeGlobal cat={cat} lineage={lineage.data} state={route} />
        ) : route.view === "proyecto" ? (
          <Proyecto cat={cat} repo={route.repo} tab={route.tab} lineage={lineage.data} />
        ) : route.view === "modelo" ? (
          <Modelo cat={cat} repo={route.repo} model={route.model} tab={route.tab} file={route.file} lineage={lineage.data} />
        ) : (
          <Proyectos cat={cat} f={f} set={set} />
        )}
        {lineage.error && <div className="error">No se pudo cargar el linaje: {lineage.error}.</div>}
      </main>
    </div>
  );
}
