"""Run with:  uvicorn server:app --reload --port 8000"""
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

import config
from app import store
from app.api_admin import router as admin_router
from app.api_client import router as client_router
from app.data_loader import build_catalog, load_properties
from app.pipeline import recommendable


@asynccontextmanager
async def lifespan(app: FastAPI):
    store.init_db()
    props, warnings = load_properties(config.PROPERTIES_CSV)
    for w in warnings[:20]:
        print("[data warning]", w)
    app.state.properties = props                       # everything (admin only)
    app.state.pool = recommendable(props)              # only available homes (client recommendations)
    app.state.catalog = build_catalog(app.state.pool)
    print(f"Loaded {len(props)} properties ({len(app.state.pool)} recommendable).")
    yield


# Interactive API docs would list every admin route to anyone, so they are switched off.
app = FastAPI(title="Smart Real Estate", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
if origins:
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False,
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type", "X-Client-Session"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith(("/api/admin", "/admin")):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "DENY"
    return response


app.include_router(client_router)
app.include_router(admin_router)


@app.get("/api/health", include_in_schema=False)
def health():
    return {"ok": True}


@app.get("/admin", include_in_schema=False)
def admin_page():
    """Static shell only. It contains no data; every data call needs a logged-in admin session."""
    return FileResponse(config.STATIC_DIR / "admin.html", headers={
        "Content-Security-Policy": "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                                   "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'",
        "Cache-Control": "no-store",
    })