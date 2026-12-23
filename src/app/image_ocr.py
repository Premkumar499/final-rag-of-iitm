"""Chandra OCR API helper for uploaded images."""

from __future__ import annotations

import os
import tempfile
from dataclasses import replace
from pathlib import Path

from dotenv import load_dotenv
from langsmith import traceable

from src.extraction.chandra_client import ChandraClient, strip_html
from src.extraction.config import ChandraConfig

load_dotenv()


@traceable(
    name="chandra.ocr_uploaded_image",
    run_type="tool",
    process_inputs=lambda d: {
        "filename": d.get("filename"),
        "image_size_bytes": len(d.get("image_bytes") or b""),
    },
)
def extract_image_text_chandra(image_bytes: bytes, filename: str = "upload.png") -> str:
    """Extract text/markdown from an uploaded image using Chandra OCR API."""
    cfg = ChandraConfig.from_env()
    api_key = cfg.api_key or os.environ.get("CHANDRA_API_KEY", "").strip()
    if not api_key:
        raise ValueError("DATALAB_API_KEY or CHANDRA_API_KEY is not set")

    if cfg.api_key != api_key:
        cfg = replace(cfg, api_key=api_key)

    suffix = Path(filename).suffix or ".png"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as tmp:
        tmp.write(image_bytes)
        tmp.flush()

        client = ChandraClient(
            config=cfg,
            cache_dir=Path("Data/extracted/metadata/chandra_cache"),
        )
        res = client.convert_image(
            Path(tmp.name),
            mode=cfg.ocr_mode or "balanced",
            output_format="markdown",
        )
        text = res.get("markdown") or res.get("text") or ""
        if not text and res.get("html"):
            text = strip_html(res["html"])
        return text.strip()
