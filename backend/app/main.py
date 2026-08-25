from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from .routes import api_router

app = FastAPI(title="RecycleRoute v2.7 Railway API", version="2.7.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api")

@app.get("/health")
def health():
    return {"status":"ok","service":"recycleroute-api","version":"2.7.0"}

web_dir = Path("/app/web")
if web_dir.exists():
    assets = web_dir / "assets"
    if assets.exists():
        app.mount("/assets", StaticFiles(directory=str(assets)), name="assets")

    @app.get("/{full_path:path}")
    async def spa(full_path: str):
        candidate = web_dir / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(web_dir / "index.html")
