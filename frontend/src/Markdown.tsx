// Markdown seguro (react-markdown no admite HTML crudo), Mermaid local y enlaces reescritos (RFC §6.4).
import { isValidElement, type ReactElement, type ReactNode, useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { type Doc, type DocContent, urls, useApi } from "./api";
import { linkTarget } from "./links";

let mermaidId = 0;

function Mermaid({ code }: { code: string }) {
  const [svg, setSvg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    import("mermaid") // se carga solo cuando hay un diagrama: es la parte más pesada del build
      .then(async ({ default: mermaid }) => {
        mermaid.initialize({ startOnLoad: false, securityLevel: "strict", theme: "neutral" });
        const { svg } = await mermaid.render(`mmd-${++mermaidId}`, code);
        if (alive) setSvg(svg);
      })
      .catch((e: Error) => alive && setError(e.message));
    return () => { alive = false; };
  }, [code]);
  if (error)
    return (
      <div>
        <div className="badge" style={{ display: "inline-block", marginBottom: 8 }}>El diagrama Mermaid no se pudo dibujar; se muestra el código.</div>
        <pre className="md-pre">{code}</pre>
      </div>
    );
  // El SVG lo genera Mermaid en modo strict, que sanea etiquetas y desactiva clics y scripts.
  return svg ? <div className="mermaid" dangerouslySetInnerHTML={{ __html: svg }} /> : <div className="muted">Dibujando diagrama…</div>;
}

const textOf = (n: ReactNode): string =>
  typeof n === "string" ? n : Array.isArray(n) ? n.map(textOf).join("") : isValidElement(n) ? textOf((n.props as { children?: ReactNode }).children) : "";

/** Renderiza ``content`` (un documento ``path`` del repo) con los enlaces resueltos contra ``docs``. */
export function Markdown({ content, repo, path, docs }: { content: string; repo: string; path: string; docs: Doc[] }) {
  return (
    <div className="md">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          pre({ children }) {
            const code = children as ReactElement<{ className?: string; children?: ReactNode }>;
            if (isValidElement(code) && code.props.className === "language-mermaid") return <Mermaid code={textOf(code.props.children).trim()} />;
            return <pre className="md-pre">{children}</pre>;
          },
          a({ href = "", children }) {
            const t = linkTarget(repo, path, href, docs);
            if (t.kind === "externo") return <a href={t.href} target="_blank" rel="noreferrer">{children}</a>;
            if (t.kind === "interno") return <a href={t.href}>{children}</a>;
            if (t.kind === "ancla") return <span>{children}</span>;
            return (
              <span title={`${href} no está publicado`}>
                <span style={{ textDecoration: "line-through", color: "var(--muted)" }}>{children}</span>{" "}
                <span style={{ fontSize: 12, color: "var(--warnText)" }}>no publicado</span>
              </span>
            );
          },
          img({ alt }) {
            return <span className="badge">Imagen omitida{alt ? `: ${alt}` : ""} (la App no muestra imágenes del repo)</span>;
          },
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}

/** Lee un documento del índice y lo muestra; si no está, muestra ``empty``. */
export function DocView({ repo, path, docs, empty }: { repo: string; path: string; docs: Doc[]; empty: string }) {
  const { data, error } = useApi<DocContent>(urls.doc(repo, path));
  if (error) return <Empty>{error === "no está publicado" ? empty : `No se pudo leer el documento: ${error}.`}</Empty>;
  if (!data) return <div className="muted">Cargando documento…</div>;
  return <Markdown content={data.content} repo={repo} path={path} docs={docs} />;
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty-dashed">{children}</div>;
}
