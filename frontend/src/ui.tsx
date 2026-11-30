// Piezas visuales y reglas compartidas por las vistas (colores y textos de la maqueta).
import type { Model, Repo } from "./api";

export const BATTLEFIELDS = ["an_bminor", "an_bmayor", "an_riesgo", "an_tesore", "an_coaam"] as const;
const BF_COLOR: Record<string, string> = {
  an_bminor: "#0369A1", an_bmayor: "#6D28D9", an_riesgo: "#BE123C", an_tesore: "#0F766E", an_coaam: "#A21CAF",
};
export const bfColor = (bf: string | null) => (bf && BF_COLOR[bf]) || "#94A3B8";

const STATUS: Record<string, { label: string; color: string }> = {
  produccion: { label: "Producción", color: "#15803D" },
  desarrollo: { label: "Desarrollo", color: "#B45309" },
  retirado: { label: "Retirado", color: "#64748B" },
};
export const STATUS_FILTERS = ["Todos", "Producción", "Desarrollo", "Retirado", "Sin estado"] as const;
export type StatusFilter = (typeof STATUS_FILTERS)[number];

/** Estado tal como se muestra. Lo que está fuera del catálogo se ve con contorno, no relleno. */
export function statusInfo(status: string | null) {
  if (status && STATUS[status]) return { ...STATUS[status], filled: true, key: STATUS[status].label };
  if (status) return { label: `${status} · fuera de catálogo`, color: "#B45309", filled: false, key: "Sin estado" };
  return { label: "Sin estado", color: "#64748B", filled: false, key: "Sin estado" };
}

export const ago = (d: number | null) =>
  d === null ? "sin publicar" : d === 0 ? "hoy" : d === 1 ? "hace 1 día" : `hace ${d} días`;

export const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

export const healthColor = (h: number) => (h >= 80 ? "var(--accent)" : h >= 50 ? "#93A8F0" : "#D97706");

export function BfTag({ bf }: { bf: string | null }) {
  const c = bfColor(bf);
  const outside = bf !== null && !BF_COLOR[bf]; // como el estado: fuera de catálogo va con contorno
  return (
    <span
      className="mono"
      title={outside ? `«${bf}» está fuera del catálogo de battlefields` : undefined}
      style={{ display: "inline-flex", alignItems: "center", gap: 7, fontSize: 12, padding: "4px 9px", borderRadius: 7, whiteSpace: "nowrap", background: c + "14", ...(outside && { outline: `1.5px dashed ${c}` }) }}
    >
      <span style={{ width: 8, height: 8, borderRadius: 2, background: c }} />
      {bf ?? "sin asignar"}
    </span>
  );
}

export function StatusDot({ status, size = 8 }: { status: string | null; size?: number }) {
  const s = statusInfo(status);
  return (
    <span
      style={{
        display: "inline-block", width: size, height: size, borderRadius: 99, boxSizing: "border-box", flex: "none",
        ...(s.filled ? { background: s.color } : { border: `2px solid ${s.color}` }),
      }}
    />
  );
}

export function SearchBox({ value, onChange, placeholder }: { value: string; onChange: (v: string) => void; placeholder: string }) {
  return (
    <label className="search">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--muted)" strokeWidth="2" aria-hidden="true">
        <circle cx="11" cy="11" r="7" />
        <path d="m20 20-3.5-3.5" />
      </svg>
      <span className="sr">{placeholder}</span>
      <input value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} />
    </label>
  );
}

export function Pills<T extends string>({ options, value, onPick, mono }: { options: readonly T[]; value: T; onPick: (v: T) => void; mono?: boolean }) {
  return (
    <div className="pills">
      {options.map((o) => (
        <button key={o} className={"pill" + (mono ? " mono" : "")} aria-pressed={value === o} onClick={() => onPick(o)}>
          {o}
        </button>
      ))}
    </div>
  );
}

/** Búsqueda por proyecto, repo o modelo, sin distinguir mayúsculas. */
export function matches(q: string, repo: Repo, models: Model[]) {
  const t = q.trim().toLowerCase();
  if (!t) return true;
  return [repo.project, repo.repo, ...models.flatMap((m) => [m.id, m.name])].some((x) => (x ?? "").toLowerCase().includes(t));
}
