"""Local OCR for paper documents (M9.9): Tesseract on this server, no external service.

A scanned or photographed paper document (an outside lab report, a referral
letter, an old prescription) becomes **draft text**. It never enters the record
until a clinician has read it against the paper, corrected it and accepted it.
Words the engine is unsure of are listed so the reviewer checks them first.

The image is processed in memory and is not stored; only its SHA-256 and size
are kept with the extraction.
"""
from __future__ import annotations

import csv
import io
import shutil
import subprocess
import time
from dataclasses import dataclass

from ..config import Settings
from .gateway import AIRequest, AIResult

LANGS = {"en": "eng", "mr": "mar", "hi": "hin"}
MAX_IMAGE_BYTES = 6 * 1024 * 1024
LOW_CONFIDENCE = 60           # Tesseract word confidence, 0–100
TIMEOUT_S = 40.0
_MAGIC = {b"\x89PNG\r\n\x1a\n": "png", b"\xff\xd8\xff": "jpeg"}


class OcrUnavailable(RuntimeError):
    """The OCR engine or a language pack is not installed on this server."""


def image_kind(data: bytes) -> str | None:
    return next((k for m, k in _MAGIC.items() if data.startswith(m)), None)


def available_languages() -> list[str]:
    exe = shutil.which("tesseract")
    if not exe:
        return []
    out = subprocess.run([exe, "--list-langs"], capture_output=True, text=True,
                         timeout=10, check=False).stdout.split()
    return [code for code, pack in LANGS.items() if pack in out]


@dataclass
class OcrOutput:
    text: str
    mean_confidence: float | None
    low_confidence_words: list[str]
    word_count: int


def _run(image: bytes, languages: list[str]) -> OcrOutput:
    exe = shutil.which("tesseract")
    if not exe:
        raise OcrUnavailable("The OCR engine (Tesseract) is not installed on this server")
    missing = [lang for lang in languages if lang not in available_languages()]
    if missing:
        raise OcrUnavailable(f"OCR language pack not installed: {', '.join(missing)}")
    lang = "+".join(LANGS[code] for code in languages)
    proc = subprocess.run([exe, "stdin", "stdout", "-l", lang, "--psm", "3", "tsv"],
                          input=image, capture_output=True, timeout=TIMEOUT_S, check=False)
    if proc.returncode != 0:
        raise ValueError("The image could not be read; try a clearer photo or scan")
    rows = list(csv.DictReader(io.StringIO(proc.stdout.decode("utf-8", "replace")),
                               delimiter="\t", quoting=csv.QUOTE_NONE))
    lines: dict[tuple[str, str, str], list[str]] = {}
    confs: list[float] = []
    low: list[str] = []
    for r in rows:
        word = (r.get("text") or "").strip()
        if r.get("level") != "5" or not word:
            continue
        key = (r["block_num"], r["par_num"], r["line_num"])
        lines.setdefault(key, []).append(word)
        conf = float(r.get("conf") or -1)
        if conf >= 0:
            confs.append(conf)
            if conf < LOW_CONFIDENCE and word not in low:
                low.append(word)
    text_lines: list[str] = []
    last_block = None
    for (block, _par, _line), words in lines.items():
        if last_block is not None and block != last_block:
            text_lines.append("")
        text_lines.append(" ".join(words))
        last_block = block
    return OcrOutput(text="\n".join(text_lines).strip(),
                     mean_confidence=round(sum(confs) / len(confs), 1) if confs else None,
                     low_confidence_words=low[:50], word_count=len(confs))


def extract(image: bytes, languages: list[str]) -> OcrOutput:
    """Direct call (evaluation script, tests). The API goes through the gateway."""
    return _run(image, languages)


class TesseractProvider:
    """Gateway provider. Runs on this server, so identifiable data (C3) may be sent
    to it: nothing leaves the machine."""
    name = "tesseract"
    inference = "live"
    local = True
    model = "tesseract-5"

    def __init__(self, image: bytes) -> None:
        self._image = image

    def max_data_class(self, settings: Settings) -> str:
        return "C3"

    def configured(self, settings: Settings) -> bool:
        return shutil.which("tesseract") is not None

    def run(self, req: AIRequest, settings: Settings) -> AIResult:
        started = time.monotonic()
        languages = req.messages[0]["languages"].split(",")
        try:
            out = _run(self._image, languages)
        except subprocess.TimeoutExpired:
            return AIResult(provider=self.name, model=self.model, inference="live",
                            status="timeout", error="OCR took too long")
        except (ValueError, OcrUnavailable) as exc:
            return AIResult(provider=self.name, model=self.model, inference="live",
                            status="failed", error=str(exc))
        return AIResult(provider=self.name, model=self.model, inference="live", status="ok",
                        output={"text": out.text, "mean_confidence": out.mean_confidence,
                                "low_confidence_words": out.low_confidence_words,
                                "word_count": out.word_count},
                        input_units=len(self._image), output_units=out.word_count,
                        latency_ms=int((time.monotonic() - started) * 1000))
