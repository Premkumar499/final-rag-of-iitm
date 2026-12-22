"""Unit and integration tests for Phase 5 (src/indexing)."""

from __future__ import annotations

import json
from pathlib import Path

import chromadb

from src.indexing.pipeline import run_phase5


class _MockEmbedder:
    model_name = "BAAI/bge-m3"

    def encode(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        return [[float(i + 1), 0.5, 0.25] for i, _ in enumerate(texts)]


def test_phase5_creates_separate_chroma_dbs(tmp_path: Path) -> None:
    p4_run = tmp_path / "phase_04" / "runs" / "run1"
    for exp_id in ("exp_a", "exp_b"):
        exp_dir = p4_run / exp_id
        exp_dir.mkdir(parents=True)
        chunk = {
            "chunk_id": f"chk_{exp_id}_1",
            "experiment_id": exp_id,
            "document_id": "doc_1",
            "type": "text_block",
            "text": f"Sample text for {exp_id}",
            "refs": [{"evidence_id": "ev_1", "pdf_page": 1}],
        }
        (exp_dir / "chunks.jsonl").write_text(json.dumps(chunk) + "\n", encoding="utf-8")

    (p4_run / "manifest.json").write_text(
        json.dumps({"experiments": [{"experiment_id": "exp_a"}, {"experiment_id": "exp_b"}]}),
        encoding="utf-8",
    )

    out_root = tmp_path / "phase_05"
    manifest = run_phase5(p4_run, output_root=out_root, embedder=_MockEmbedder())

    assert manifest["model_name"] == "BAAI/bge-m3"
    assert len(manifest["experiments"]) == 2
    for exp_info in manifest["experiments"]:
        assert exp_info["chunks_indexed"] == 1
        client = chromadb.PersistentClient(path=exp_info["chroma_dir"])
        col = client.get_collection(exp_info["collection_name"])
        assert col.count() == 1
