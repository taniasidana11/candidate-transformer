"""FastAPI web server wrapping the candidate-transformer pipeline."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

# Add src/ to path so the package resolves without installation
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "src"))

from candidate_transformer.config import OutputConfig, default_config
from candidate_transformer.pipeline import run

SAMPLES_INPUTS = ROOT / "samples" / "inputs"
SAMPLES_CONFIGS = ROOT / "samples" / "configs"
WEBAPP_DIR = Path(__file__).parent

app = FastAPI(title="Candidate Transformer UI", version="1.0.0")


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _load_config(config_json: Optional[str]) -> OutputConfig:
    if not config_json or config_json.strip() in ("", "null", "{}"):
        return default_config()
    try:
        data = json.loads(config_json)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid config JSON: {exc}")
    return OutputConfig.from_dict(data)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
async def index():
    html_path = WEBAPP_DIR / "index.html"
    return HTMLResponse(content=html_path.read_text(), status_code=200)


@app.post("/api/run")
async def run_pipeline(
    files: List[UploadFile] = File(default=[]),
    config_json: Optional[str] = Form(default=None),
    use_samples: bool = Form(default=False),
    region: str = Form(default="US"),
):
    tmp_dir = tempfile.mkdtemp(prefix="ct_webapp_")
    try:
        input_paths: List[str] = []

        if use_samples:
            for f in sorted(SAMPLES_INPUTS.iterdir()):
                if f.suffix in (".csv", ".json", ".txt"):
                    input_paths.append(str(f))
        else:
            if not files:
                raise HTTPException(status_code=400, detail="No files uploaded.")
            for upload in files:
                dest = Path(tmp_dir) / upload.filename
                with dest.open("wb") as fh:
                    shutil.copyfileobj(upload.file, fh)
                input_paths.append(str(dest))

        config = _load_config(config_json)
        result = run(input_paths, config=config, default_region=region)

        return {
            "profiles": [p.to_dict() for p in result.profiles],
            "projected": result.projected,
            "validation": result.validation,
            "source_log": result.source_log,
            "all_valid": result.all_valid,
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


@app.get("/api/sample-configs")
async def sample_configs():
    configs: Dict[str, Any] = {}
    for p in sorted(SAMPLES_CONFIGS.glob("*.json")):
        try:
            configs[p.stem] = json.loads(p.read_text())
        except Exception:
            pass
    return configs


@app.get("/api/sample-inputs")
async def sample_inputs():
    files = []
    for p in sorted(SAMPLES_INPUTS.iterdir()):
        if p.suffix in (".csv", ".json", ".txt"):
            files.append({"name": p.name, "size": p.stat().st_size, "type": p.suffix})
    return files
