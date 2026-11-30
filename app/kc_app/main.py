"""App del Knowledge Center: API de solo lectura sobre el índice y el frontend compilado."""
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles

from kc_app import data

CACHE_TTL_S = 120
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

log = logging.getLogger("kc_app")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

app = FastAPI(title="Knowledge Center de Analytics", docs_url=None, redoc_url=None)
_cache: dict[tuple, tuple[float, object]] = {}


def _cached(key: tuple, load):
    """Devuelve el valor de ``load()`` guardado hasta ``CACHE_TTL_S`` segundos bajo ``key``."""
    hit = _cache.get(key)
    if hit is None or time.monotonic() - hit[0] > CACHE_TTL_S:
        hit = _cache[key] = (time.monotonic(), load())
    return hit[1]


@app.middleware("http")
async def log_user(request: Request, call_next):
    """Registra quién consulta cada ruta de la API, sin guardar contenido (guía, sección App)."""
    if request.url.path.startswith("/api/"):
        log.info("acceso user=%s path=%s", request.headers.get("x-forwarded-email", "-"), request.url.path)
    return await call_next(request)


@app.get("/api/salud")
def salud() -> dict:
    """Comprobación de vida, sin tocar el warehouse."""
    return {"ok": True}


@app.get("/api/catalogo")
def catalogo() -> dict:
    """Repos y modelos del índice."""
    def load():
        now = datetime.now(timezone.utc)
        return {**data.load_catalog(now), "generated_at": now.isoformat()}
    return _cached(("catalogo",), load)


@app.get("/api/linaje")
def linaje() -> list[dict]:
    """Todas las aristas de linaje, para el grafo global y el de cada proyecto o modelo."""
    return _cached(("linaje",), data.load_lineage)


@app.get("/api/repos/{repo}/docs")
def docs(repo: str) -> list[dict]:
    """Lista de documentos publicados de un repo (sin contenido)."""
    return _cached(("docs", repo), lambda: data.load_docs(repo))


@app.get("/api/doc")
def doc(repo: str, path: str) -> dict:
    """Contenido de un documento del repo."""
    found = _cached(("doc", repo, path), lambda: data.load_doc(repo, path))
    if found is None:
        raise HTTPException(404, "Documento no publicado.")
    return found


@app.get("/api/buscar")
def buscar(q: str) -> list[dict]:
    """Búsqueda de texto en todos los documentos publicados."""
    q = q.strip()
    if len(q) < 3:
        raise HTTPException(400, "La búsqueda necesita al menos 3 caracteres.")
    return _cached(("buscar", q.lower()), lambda: data.search_docs(q))


@app.post("/api/refrescar")
def refrescar() -> dict:
    """Vacía la caché para que la próxima lectura vaya al índice. No reindexa (eso es del job)."""
    _cache.clear()
    return {"ok": True}


# Va al final: todo lo que no es /api/... lo sirve el build de Vite.
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True, check_dir=False), name="static")
