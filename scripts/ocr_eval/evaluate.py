"""OCR accuracy on the synthetic evaluation set (M9.9).

Runs the API's own OCR function (app.ai.ocr.extract, local Tesseract) on every
image in apps/api/tests/fixtures/ocr and reports character and word error rates
(Levenshtein distance / reference length, whitespace normalised).

    cd apps/api && python ../../scripts/ocr_eval/evaluate.py [--json out.json]

Synthetic, clean renders: these numbers are an upper bound. Real photos of
real documents will do worse; that needs a field evaluation (owner gate).
"""
from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps" / "api"))
from app.ai.ocr import extract  # noqa: E402

FIX = ROOT / "apps" / "api" / "tests" / "fixtures" / "ocr"


def norm(s: str) -> str:
    return " ".join(unicodedata.normalize("NFC", s).split())


def lev(a, b) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    args = ap.parse_args()
    rows = []
    for img in sorted(FIX.glob("*.png")):
        ref = norm(img.with_suffix(".txt").read_text(encoding="utf-8"))
        langs = img.with_suffix(".lang").read_text().strip().split(",")
        out = extract(img.read_bytes(), langs)
        hyp = norm(out.text)
        cer = lev(ref, hyp) / max(len(ref), 1)
        wer = lev(ref.split(), hyp.split()) / max(len(ref.split()), 1)
        rows.append({"sample": img.stem, "languages": langs, "chars": len(ref),
                     "cer": round(cer, 4), "wer": round(wer, 4),
                     "mean_confidence": out.mean_confidence,
                     "low_confidence_words": len(out.low_confidence_words)})
    by_lang: dict[str, list[dict]] = {}
    for r in rows:
        by_lang.setdefault(r["languages"][0], []).append(r)
    print("| Sample | Languages | Characters | CER | WER | Mean confidence |")
    print("|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['sample']} | {'+'.join(r['languages'])} | {r['chars']} | "
              f"{r['cer']:.1%} | {r['wer']:.1%} | {r['mean_confidence']} |")
    print()
    print("| Primary language | Samples | Character-weighted CER | Mean WER |")
    print("|---|---|---|---|")
    summary = {}
    for lang, rs in by_lang.items():
        chars = sum(r["chars"] for r in rs)
        cer = sum(r["cer"] * r["chars"] for r in rs) / chars
        wer = sum(r["wer"] for r in rs) / len(rs)
        summary[lang] = {"samples": len(rs), "cer": round(cer, 4), "wer": round(wer, 4)}
        print(f"| {lang} | {len(rs)} | {cer:.1%} | {wer:.1%} |")
    if args.json:
        Path(args.json).write_text(json.dumps({"rows": rows, "summary": summary}, indent=1))


if __name__ == "__main__":
    main()
