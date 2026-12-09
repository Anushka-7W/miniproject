"""FastAPI entry point.
  /api/client/*  : client API (sanitised data only, per-session token)
  /api/admin/*   : admin API (server-side session cookie, role checks)
  /admin         : admin dashboard shell (contains no data; every data call is authenticated)
"""
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

import config
from app import pipeline, store
from app.api_admin import router as admin_router
from app.api_admin_properties import router as admin_properties_router
from app.api_client import router as client_router
from app.data_loader import build_catalog, load_properties


@asynccontextmanager
async def lifespan(app: FastAPI):
    store.init_db()
    properties, warnings = load_properties(config.PROPERTIES_CSV)
    app.state.properties = properties
    app.state.pool = pipeline.recommendable(properties)
    app.state.catalog = build_catalog(properties)
    print(f"Loaded {len(properties)} properties ({len(app.state.pool)} recommendable).")
    for w in warnings[:20]:
        print("  [data warning]", w)
    if len(warnings) > 20:
        print(f"  ... and {len(warnings) - 20} more warnings")
    yield


_DOCS = os.getenv("ENABLE_API_DOCS", "false").lower() == "true"
app = FastAPI(title="Smart Real Estate API", lifespan=lifespan,
              docs_url="/docs" if _DOCS else None, redoc_url=None,
              openapi_url="/openapi.json" if _DOCS else None)

if config.CORS_ORIGINS:
    # Client API only needs a header token; credentials are NOT allowed cross-origin,
    # so the admin cookie can never be used from another origin.
    app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_credentials=False,
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type", "X-Client-Session"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    path = request.url.path
    if path.startswith("/api/admin") or path.startswith("/admin"):
        response.headers["Cache-Control"] = "no-store"
    return response


app.include_router(client_router)
app.include_router(admin_properties_router)
app.include_router(admin_router)

_ADMIN_CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
              "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


@app.get("/admin", include_in_schema=False)
@app.get("/admin/", include_in_schema=False)
def admin_page():
    return FileResponse(config.STATIC_DIR / "admin.html", media_type="text/html",
                        headers={"Content-Security-Policy": _ADMIN_CSP, "Cache-Control": "no-store",
                                 "X-Robots-Tag": "noindex, nofollow"})


@app.get("/", include_in_schema=False)
def root():
    return JSONResponse({"service": "smart-real-estate", "client_api": "/api/client"})