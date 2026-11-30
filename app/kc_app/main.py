"""App del Knowledge Center: API de solo lectura sobre el índice y el frontend compilado."""
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles

from kc_app import data

CACHE_TTL_S = 120
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

log = logging.getLogger("kc_app")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

app = FastAPI(title="Knowledge Center de Analytics", docs_url=None, redoc_url=None)
_cache: dict = {"at": 0.0, "value": None}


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
    """Repos y modelos del índice, con caché de ``CACHE_TTL_S`` segundos."""
    if _cache["value"] is None or time.monotonic() - _cache["at"] > CACHE_TTL_S:
        now = datetime.now(timezone.utc)
        _cache["value"] = {**data.load_catalog(now), "generated_at": now.isoformat()}
        _cache["at"] = time.monotonic()
    return _cache["value"]


# Va al final: todo lo que no es /api/... lo sirve el build de Vite.
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True, check_dir=False), name="static")
