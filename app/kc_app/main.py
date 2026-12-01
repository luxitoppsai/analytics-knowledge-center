"""App del Knowledge Center: API de solo lectura sobre el índice en memoria y el frontend compilado."""

import logging
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles

from kc_app import data

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

log = logging.getLogger("kc_app")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

app = FastAPI(title="Knowledge Center de Analytics", docs_url=None, redoc_url=None)


@app.middleware("http")
async def log_user(request: Request, call_next):
    """Registra quién consulta cada ruta de la API, sin guardar contenido (guía, sección App)."""
    if request.url.path.startswith("/api/"):
        log.info("acceso user=%s path=%s", request.headers.get("x-forwarded-email", "-"), request.url.path)
    return await call_next(request)


@app.get("/api/salud")
def salud() -> dict:
    """Comprobación de vida y fecha en que se armó el índice desplegado."""
    return {"ok": True, "generated_at": data.index()["generated_at"]}


@app.get("/api/catalogo")
def catalogo() -> dict:
    """Repos y modelos del índice."""
    return data.load_catalog(datetime.now(UTC))


@app.get("/api/linaje")
def linaje() -> list[dict]:
    """Todas las aristas de linaje, para el grafo global y el de cada proyecto o modelo."""
    return data.load_lineage()


@app.get("/api/repos/{repo}/docs")
def docs(repo: str) -> list[dict]:
    """Lista de documentos publicados de un repo (sin contenido)."""
    return data.load_docs(repo)


@app.get("/api/doc")
def doc(repo: str, path: str) -> dict:
    """Contenido de un documento del repo."""
    found = data.load_doc(repo, path)
    if found is None:
        raise HTTPException(404, "Documento no publicado.")
    return found


@app.get("/api/buscar")
def buscar(q: str) -> list[dict]:
    """Búsqueda de texto en todos los documentos publicados."""
    q = q.strip()
    if len(q) < 3:
        raise HTTPException(400, "La búsqueda necesita al menos 3 caracteres.")
    return data.search_docs(q)


# Va al final: todo lo que no es /api/... lo sirve el build de Vite.
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True, check_dir=False), name="static")
