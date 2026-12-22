"""Phase 5 orchestration pipeline: embed Phase 4 chunks into separate ChromaDBs."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Protocol

from src.evidence.storage import write_atomic_json, write_atomic_text
from src.indexing.chroma_store import index_chunks_to_chroma
from src.indexing.embedder import BGEEmbedder


class EmbedderProtocol(Protocol):
    model_name: str

    def encode(self, texts: list[str], batch_size: int = 32) -> list[list[float]]: ...


def run_phase5(
    phase4_run_dir: Path,
    output_root: Path = Path("Data/phase_05"),
    model_name: str = "BAAI/bge-m3",
    batch_size: int = 32,
    embedder: EmbedderProtocol | None = None,
) -> dict[str, Any]:
    """Embed each Phase 4 experiment and store it in its own ChromaDB directory."""
    t0 = time.perf_counter()
    p4_manifest_path = phase4_run_dir / "manifest.json"
    if not p4_manifest_path.exists():
        raise FileNotFoundError(f"Phase 4 manifest not found: {p4_manifest_path}")

    p4_manifest = json.loads(p4_manifest_path.read_text(encoding="utf-8"))
    if embedder is None:
        embedder = BGEEmbedder(model_name=model_name)

    indexed_experiments: list[dict[str, Any]] = []
    for exp in p4_manifest.get("experiments", []):
        exp_id = exp["experiment_id"]
        chunks_path = phase4_run_dir / exp_id / "chunks.jsonl"
        if not chunks_path.exists():
            raise FileNotFoundError(f"Missing chunks.jsonl for {exp_id}: {chunks_path}")

        chunks: list[dict[str, Any]] = []
        with open(chunks_path, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    chunks.append(json.loads(line))

        texts = [c.get("text") or "" for c in chunks]
        embeddings = embedder.encode(texts, batch_size=batch_size) if texts else []

        chroma_dir = output_root / "chroma" / exp_id
        stored_count = (
            index_chunks_to_chroma(
                chroma_dir=chroma_dir,
                collection_name=exp_id,
                chunks=chunks,
                embeddings=embeddings,
            )
            if chunks
            else 0
        )

        indexed_experiments.append(
            {
                "experiment_id": exp_id,
                "chroma_dir": str(chroma_dir),
                "collection_name": exp_id,
                "chunks_indexed": stored_count,
            }
        )

    manifest = {
        "schema_version": "phase5-v1",
        "model_name": getattr(embedder, "model_name", model_name),
        "phase4_run_dir": str(phase4_run_dir),
        "experiments": indexed_experiments,
        "elapsed_seconds": round(time.perf_counter() - t0, 4),
    }
    write_atomic_json(output_root / "manifest.json", manifest)
    write_atomic_text(output_root / "COMPLETE", f"{manifest['model_name']}\n")
    return manifest
