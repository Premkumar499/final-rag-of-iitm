# Multimodal RAG — CIT Hackathon PS03 (Phases 1 & 2)

- **Phase 1:** Read-only PDF dataset inspection using `pypdfium2`.
- **Phase 2:** Content detection (`PP-DocLayout_plus-L`) and multimodal extraction (`pypdfium2`, `pdfplumber`, `PaddleOCR`, `PP-StructureV3`, and `PP-Chart2Table` with OCR fallback).

## Structure

```text
Multimodal-Rag/
├── Data/                         # Original PDF dataset (unchanged; note case-insensitive Data/ == data/ on macOS)
│   ├── inspection/               # Phase 1 JSON/JSONL inspection outputs
│   └── extracted/                # Phase 2 extracted content and metadata
│       ├── text/
│       ├── tables/
│       ├── charts/
│       ├── images/
│       ├── metadata/
│       └── extraction_summary.json
├── src/
│   ├── __init__.py
│   ├── inspection/
│   │   ├── __init__.py
│   │   └── pdf_inspector.py
│   └── extraction/
│       ├── __init__.py
│       ├── coordinates.py
│       ├── layout_detector.py
│       ├── extraction_router.py
│       ├── text_extractor.py
│       ├── ocr_extractor.py
│       ├── table_extractor.py
│       ├── chart_extractor.py
│       └── pipeline.py
├── tests/
│   ├── test_pdf_inspector.py
│   └── test_extraction.py
├── requirements.txt
└── README.md
```

## Setup & Reproduction

Use the isolated virtual environment `.venv` (Python 3.13.7, Apple Silicon ARM64 CPU):

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Run Phase 1 inspection:

```bash
.venv/bin/python -m src.inspection.pdf_inspector --input-dir Data --output-dir data/inspection
```

Run Phase 2 extraction:

```bash
.venv/bin/python -m src.extraction.pipeline --input-dir Data --inspection-dir data/inspection --output-dir data/extracted --max-chart-vlm 5
```

Run all tests:

```bash
.venv/bin/python -m pytest -v tests/test_pdf_inspector.py tests/test_extraction.py
```
# final-rag-of-iitm
