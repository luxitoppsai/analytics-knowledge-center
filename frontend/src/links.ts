// Enlaces dentro de los documentos: lo relativo a otro .md publicado se convierte en ruta de la App.
import type { Doc } from "./api";
import { modelHref, projectHref } from "./route";

/** Resuelve ``target`` relativo al documento ``from`` (ruta dentro del repo). ``null`` si es externo o un ancla. */
export function resolvePath(from: string, target: string): string | null {
  if (/^[a-z][a-z0-9+.-]*:/i.test(target) || target.startsWith("#") || target.startsWith("//")) return null;
  const clean = target.split("#")[0].split("?")[0];
  const base = clean.startsWith("/") ? [] : from.split("/").slice(0, -1);
  for (const part of clean.split("/")) {
    if (part === "..") base.pop();
    else if (part && part !== ".") base.push(part);
  }
  return base.join("/");
}

/** Ruta de la App que muestra un documento publicado. */
export function docHref(repo: string, doc: Doc): string {
  if (doc.type === "readme" || !doc.model) return projectHref(repo, "readme");
  if (doc.type === "technical") return modelHref(repo, doc.model, "tecnica", doc.path.split("/").pop()!);
  if (doc.type === "lineage") return modelHref(repo, doc.model, "linaje");
  return modelHref(repo, doc.model, "ficha");
}

export type LinkTarget = { kind: "externo"; href: string } | { kind: "interno"; href: string } | { kind: "roto" } | { kind: "ancla" };

/** Decide a dónde lleva un enlace de un documento del repo. */
export function linkTarget(repo: string, from: string, target: string, docs: Doc[]): LinkTarget {
  if (target.startsWith("#")) return { kind: "ancla" };
  const path = resolvePath(from, target);
  if (path === null) return { kind: "externo", href: target };
  const doc = docs.find((d) => d.path === path);
  return doc ? { kind: "interno", href: docHref(repo, doc) } : { kind: "roto" };
}
