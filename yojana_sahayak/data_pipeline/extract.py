"""
Structured field extraction from myscheme.gov.in scheme PDFs.

    python -m yojana_sahayak.data_pipeline.extract --pdf-dir raw_pdfs --out data/schemes_raw.json

Each section runs until the next *known* section heading (not the next line
that happens to start with a capital letter, which cut most bullet lists), and
long sections are cut at a sentence boundary instead of mid-word.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from yojana_sahayak.quality import fix_mojibake, trim_to_sentence

MAX_FIELD_CHARS = 1200

# Headings used on myscheme.gov.in scheme pages, in any order.
_HEADINGS = {
    "description": ["Details", "About", "Overview", "Description", "Objective"],
    "benefits": ["Benefits", "What You Get", "Incentives", "Financial Assistance"],
    "eligibility": ["Eligibility", "Eligibility Criteria", "Who Can Apply"],
    "exclusions": ["Exclusions"],
    "application_process": ["Application Process", "How To Apply", "How to Avail"],
    "documents": ["Documents Required", "Documents"],
    "faq": ["Frequently Asked Questions", "FAQs", "FAQ"],
    "sources": ["Sources And References", "References"],
}
_ALL_HEADINGS = sorted({h for hs in _HEADINGS.values() for h in hs}, key=len, reverse=True)
_HEADING_LINE = re.compile(
    r"^\s*(" + "|".join(re.escape(h) for h in _ALL_HEADINGS) + r")\s*:?\s*$",
    re.IGNORECASE | re.MULTILINE,
)


def extract_text_from_pdf(pdf_path: Path) -> str:
    try:
        import fitz  # PyMuPDF
        with fitz.open(str(pdf_path)) as doc:
            return "".join(page.get_text() for page in doc).strip()
    except Exception:
        return ""


def _section_of(heading: str) -> str:
    h = heading.strip().lower()
    for field, names in _HEADINGS.items():
        if any(h == n.lower() for n in names):
            return field
    return ""


def parse_scheme(text: str, filename: str) -> dict:
    text = fix_mojibake(text)
    result: dict = {"source_file": filename}
    for line in text.splitlines()[:5]:
        line = line.strip()
        if len(line) > 5 and not line.startswith("http") and not line.isdigit():
            result["name"] = line
            break
    result.setdefault("name", Path(filename).stem.replace("-", " ").title())

    marks = list(_HEADING_LINE.finditer(text))
    for i, m in enumerate(marks):
        field = _section_of(m.group(1))
        if not field or field in result:
            continue
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        body = re.sub(r"\s+", " ", text[m.end():end]).strip()
        if len(body) > MAX_FIELD_CHARS:
            body = trim_to_sentence(body[:MAX_FIELD_CHARS]) or body[:MAX_FIELD_CHARS]
        if len(body) > 30:
            result[field] = body
    if "documents" in result:
        result["application_process"] = (
            result.get("application_process", "") + " Documents required: " + result["documents"]
        ).strip()
    return result


def extract_all(pdf_dir: str = "./raw_pdfs") -> list[dict]:
    import sys
    try:
        import fitz  # noqa: F401
    except ImportError:
        print("Error: PyMuPDF is required for PDF extraction. Run: pip install pymupdf", file=sys.stderr)
        return []

    from tqdm import tqdm

    pdf_files = sorted(Path(pdf_dir).rglob("*.pdf"))
    schemes = []
    for pdf_path in tqdm(pdf_files, desc="Extracting"):
        text = extract_text_from_pdf(pdf_path)
        if len(text) < 100:
            continue
        parsed = parse_scheme(text, pdf_path.name)
        if any(parsed.get(f) for f in ("description", "eligibility", "benefits", "application_process")):
            schemes.append(parsed)
    print(f"Parsed {len(schemes)} / {len(pdf_files)} PDFs with at least one field")
    return schemes


def main() -> None:
    ap = argparse.ArgumentParser(description="Extract scheme fields from PDFs.")
    ap.add_argument("--pdf-dir", default="raw_pdfs")
    ap.add_argument("--out", default="data/schemes_raw.json")
    args = ap.parse_args()
    schemes = extract_all(args.pdf_dir)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(schemes, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
