"""Reusable Datalab Chandra API client with async polling, retries, and local caching."""

from __future__ import annotations

import hashlib
import html as html_lib
import json
import random
import re
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Any

import requests

from src.extraction.config import ChandraConfig
from src.extraction.coordinates import crop_local_to_full_image_px, image_px_to_pdf_pt_tl

TAG_RE = re.compile(r"<[^>]+>")


class ChandraAPIError(RuntimeError):
    """Non-retryable or exhausted Chandra API error."""

    def __init__(self, message: str, status_code: int | None = None, retryable: bool = False) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


def strip_html(html_text: str) -> str:
    """Convert block HTML to plain text while preserving line breaks."""
    if not html_text:
        return ""
    text = re.sub(r"</?(?:p|br|div|li|tr|h[1-6])[^>]*>", "\n", html_text, flags=re.IGNORECASE)
    text = TAG_RE.sub(" ", text)
    text = html_lib.unescape(text)
    lines = [" ".join(ln.split()) for ln in text.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def _compute_cache_key(
    image_bytes: bytes,
    mode: str,
    extras: str | None,
    output_format: str,
    api_url: str,
) -> str:
    h = hashlib.sha256()
    h.update(image_bytes)
    h.update(f"|{mode}|{extras or ''}|{output_format}|{api_url}".encode("utf-8"))
    return h.hexdigest()


class ChandraClient:
    """Thread-safe HTTP client for Datalab /api/v1/convert with caching and polling."""

    def __init__(
        self,
        config: ChandraConfig | None = None,
        cache_dir: Path | None = None,
        session: requests.Session | None = None,
    ) -> None:
        self.config = config or ChandraConfig.from_env()
        self.cache_dir = cache_dir or Path("data/extracted/metadata/chandra_cache")
        self.req_dir = self.cache_dir / "requests"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.req_dir.mkdir(parents=True, exist_ok=True)

        self._session = session or requests.Session()
        self._lock = threading.Lock()
        self.stats: Counter[str] = Counter()
        self.total_api_seconds: float = 0.0
        self.max_credits: float | None = None
        self.credits_used: float = 0.0
        self.actual_cost_cents: float = 0.0

    @staticmethod
    def estimate_call_credits(mode: str, extras: str | None) -> float:
        base = 2.0 if mode == "accurate" else 1.0
        addon = 1.0 if extras and "chart_understanding" in extras else 0.0
        return base + addon

    def convert_image(
        self,
        image_path: Path,
        mode: str | None = None,
        extras: str | None = None,
        output_format: str = "json",
    ) -> dict[str, Any]:
        """Submit an image to Datalab /api/v1/convert, poll until complete, and cache result."""
        use_mode = mode or self.config.ocr_mode
        image_bytes = image_path.read_bytes()
        cache_key = _compute_cache_key(
            image_bytes=image_bytes,
            mode=use_mode,
            extras=extras,
            output_format=output_format,
            api_url=self.config.api_url,
        )
        cache_path = self.cache_dir / f"{cache_key}.json"
        if cache_path.exists():
            with self._lock:
                self.stats["cache_hits"] += 1
            return json.loads(cache_path.read_text(encoding="utf-8"))

        if not self.config.api_key:
            raise ChandraAPIError(
                "DATALAB_API_KEY is not configured in environment or .env",
                status_code=401,
                retryable=False,
            )

        call_credits = self.estimate_call_credits(use_mode, extras)
        with self._lock:
            if self.max_credits is not None and (self.credits_used + call_credits) > self.max_credits:
                raise ChandraAPIError(
                    f"Credit budget limit reached ({self.credits_used:.1f}/{self.max_credits:.1f} credits used; next call needs {call_credits:.1f})",
                    status_code=402,
                    retryable=False,
                )

        t0 = time.perf_counter()
        req_state_path = self.req_dir / f"{cache_key}.json"
        check_url: str | None = None
        if req_state_path.exists():
            try:
                saved = json.loads(req_state_path.read_text(encoding="utf-8"))
                check_url = saved.get("request_check_url")
            except Exception:
                check_url = None

        if not check_url:
            submit_resp = self._submit_with_retries(
                image_path=image_path,
                image_bytes=image_bytes,
                mode=use_mode,
                extras=extras,
                output_format=output_format,
            )
            check_url = submit_resp.get("request_check_url")
            if not check_url:
                raise ChandraAPIError(f"Missing request_check_url in response: {submit_resp}")
            req_state_path.write_text(
                json.dumps(
                    {
                        "request_id": submit_resp.get("request_id"),
                        "request_check_url": check_url,
                        "mode": use_mode,
                        "extras": extras,
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

        result_payload = self._poll_until_complete(check_url)
        elapsed = time.perf_counter() - t0
        cost_cents = float(
            (result_payload.get("cost_breakdown") or {}).get("final_cost_cents")
            or result_payload.get("total_cost")
            or 0.0
        )
        with self._lock:
            self.total_api_seconds += elapsed
            self.stats["successful_jobs"] += 1
            self.credits_used += call_credits
            self.actual_cost_cents += cost_cents

        cache_path.write_text(json.dumps(result_payload, indent=2), encoding="utf-8")
        return result_payload

    def _submit_with_retries(
        self,
        image_path: Path,
        image_bytes: bytes,
        mode: str,
        extras: str | None,
        output_format: str,
    ) -> dict[str, Any]:
        headers = {"X-API-Key": self.config.api_key}
        data: dict[str, str] = {
            "output_format": output_format,
            "mode": mode,
        }
        if extras:
            data["extras"] = extras

        last_err: Exception | None = None
        for attempt in range(self.config.max_retries + 1):
            with self._lock:
                self.stats["submitted_requests"] += 1
            try:
                files = {"file": (image_path.name, image_bytes, "image/png")}
                resp = self._session.post(
                    self.config.api_url,
                    headers=headers,
                    data=data,
                    files=files,
                    timeout=self.config.request_timeout_seconds,
                )
                if resp.status_code in (400, 401, 402, 403, 422):
                    with self._lock:
                        self.stats["failed_jobs"] += 1
                    raise ChandraAPIError(
                        f"Chandra API permanent error {resp.status_code}: {resp.text[:300]}",
                        status_code=resp.status_code,
                        retryable=False,
                    )
                if resp.status_code == 429 or resp.status_code >= 500:
                    retry_after = float(resp.headers.get("Retry-After", "0") or 0)
                    raise ChandraAPIError(
                        f"Chandra API retryable error {resp.status_code}: {resp.text[:200]}",
                        status_code=resp.status_code,
                        retryable=True,
                    ) if retry_after == 0 else _RetryWithDelay(
                        f"Chandra API rate-limited {resp.status_code}",
                        delay=retry_after,
                        status_code=resp.status_code,
                    )

                resp.raise_for_status()
                payload = resp.json()
                if not payload.get("success", True):
                    raise ChandraAPIError(f"Chandra submission unsuccessful: {payload}")
                return payload
            except _RetryWithDelay as exc:
                last_err = exc
                if attempt < self.config.max_retries:
                    with self._lock:
                        self.stats["retried_requests"] += 1
                    time.sleep(exc.delay)
                    continue
                break
            except (ChandraAPIError, requests.RequestException) as exc:
                if isinstance(exc, ChandraAPIError) and not exc.retryable:
                    raise
                last_err = exc
                if attempt < self.config.max_retries:
                    with self._lock:
                        self.stats["retried_requests"] += 1
                    backoff = (2 ** attempt) + random.uniform(0.1, 0.5)
                    time.sleep(backoff)
                    continue
                break

        with self._lock:
            self.stats["failed_jobs"] += 1
        raise ChandraAPIError(f"Chandra submission failed after retries: {last_err}", retryable=True)

    def _poll_until_complete(self, check_url: str) -> dict[str, Any]:
        headers = {"X-API-Key": self.config.api_key}
        deadline = time.perf_counter() + self.config.max_poll_seconds

        while time.perf_counter() < deadline:
            with self._lock:
                self.stats["polled_requests"] += 1
            try:
                resp = self._session.get(
                    check_url,
                    headers=headers,
                    timeout=self.config.request_timeout_seconds,
                )
                if resp.status_code in (401, 403, 404):
                    raise ChandraAPIError(
                        f"Chandra poll error {resp.status_code}: {resp.text[:200]}",
                        status_code=resp.status_code,
                        retryable=False,
                    )
                if resp.status_code == 429 or resp.status_code >= 500:
                    retry_after = float(resp.headers.get("Retry-After", "0") or 0)
                    time.sleep(max(self.config.poll_interval_seconds, retry_after))
                    continue
                resp.raise_for_status()
                payload = resp.json()
            except requests.RequestException:
                time.sleep(self.config.poll_interval_seconds)
                continue

            status = str(payload.get("status", "")).lower()
            if status == "complete":
                if payload.get("success") is False:
                    raise ChandraAPIError(f"Chandra job failed: {payload.get('error') or payload}")
                return payload
            if status in ("failed", "error"):
                raise ChandraAPIError(f"Chandra job failed: {payload.get('error') or payload}")

            time.sleep(self.config.poll_interval_seconds)

        raise ChandraAPIError(f"Chandra polling timed out after {self.config.max_poll_seconds}s", retryable=True)


class _RetryWithDelay(ChandraAPIError):
    def __init__(self, message: str, delay: float, status_code: int | None = None) -> None:
        super().__init__(message, status_code=status_code, retryable=True)
        self.delay = delay


def _iter_json_blocks(node: Any) -> list[dict[str, Any]]:
    """Flatten nested Chandra JSON children into leaf/content blocks."""
    out: list[dict[str, Any]] = []
    if isinstance(node, dict):
        children = node.get("children")
        btype = node.get("block_type") or node.get("type")
        if btype and btype not in ("Document", "Page"):
            out.append(node)
        if isinstance(children, list):
            for ch in children:
                out.extend(_iter_json_blocks(ch))
    elif isinstance(node, list):
        for item in node:
            out.extend(_iter_json_blocks(item))
    return out


def _map_chandra_bbox(
    raw_bbox: Any,
    img_width: int,
    img_height: int,
    page_width_pt: float,
    page_height_pt: float,
    crop_origin_px: tuple[float, float] = (0.0, 0.0),
) -> list[float] | None:
    """Map Chandra bbox (pixel coords relative to submitted image) to pdf_pt_tl."""
    if not isinstance(raw_bbox, (list, tuple)) or len(raw_bbox) < 4:
        return None
    coords = [float(v) for v in raw_bbox[:4]]
    full_px = crop_local_to_full_image_px(coords, crop_origin_px)
    return image_px_to_pdf_pt_tl(
        full_px,
        img_width=img_width,
        img_height=img_height,
        page_width_pt=page_width_pt,
        page_height_pt=page_height_pt,
    )


def normalize_chandra_ocr_blocks(
    payload: dict[str, Any],
    region_id: str,
    filename: str,
    physical_page_number: int,
    img_width: int,
    img_height: int,
    page_width_pt: float,
    page_height_pt: float,
    crop_origin_px: tuple[float, float] = (0.0, 0.0),
) -> list[dict[str, Any]]:
    """Normalize Chandra JSON blocks into internal OCRBlock dicts."""
    root = payload.get("json") or {}
    raw_blocks = _iter_json_blocks(root)
    blocks: list[dict[str, Any]] = []

    idx = 0
    for blk in raw_blocks:
        btype = str(blk.get("block_type") or blk.get("type") or "")
        if btype in ("TableCell",):
            # Avoid duplicating individual table cells alongside parent Table/text
            continue
        text = str(blk.get("text") or "").strip()
        if not text and blk.get("html"):
            text = strip_html(str(blk["html"]))
        if not text:
            continue

        idx += 1
        bbox_pt = _map_chandra_bbox(
            blk.get("bbox"),
            img_width=img_width,
            img_height=img_height,
            page_width_pt=page_width_pt,
            page_height_pt=page_height_pt,
            crop_origin_px=crop_origin_px,
        )
        blocks.append({
            "ocr_block_id": f"{region_id}_chandra_{idx:03d}",
            "extracted_text": text,
            "source_filename": filename,
            "physical_page_number": physical_page_number,
            "bbox_pt_tl": bbox_pt,
            "recognition_confidence": None,
            "extraction_method": "chandra_ocr",
            "verification_status": "unverified",
        })
    return blocks
