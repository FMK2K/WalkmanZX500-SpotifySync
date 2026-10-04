"""md_to_docx.py — minimal Markdown -> .docx converter for the SDD docs.

No pandoc on this machine; the SDD .docx files were originally produced by
python-docx (see docProps/core.xml). This reproduces that: headings, tables,
fenced code, bullet/numbered lists, blockquotes, and **bold** / `code` inline
runs. Not a general Markdown engine — just enough for docs/SDD_*.md.

    python docs/md_to_docx.py docs/SDD_MK13.md            # -> docs/SDD_MK13.docx
    python docs/md_to_docx.py docs/SDD_MK13.md out.docx

Run with anaconda base python (has python-docx). See CLAUDE.md / memory
`project-runtime-interpreter`.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

_INLINE = re.compile(r"(\*\*.+?\*\*|`[^`]+`)")


def _add_runs(paragraph, text: str) -> None:
    """Split text on **bold** / `code` and add styled runs."""
    for part in _INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            paragraph.add_run(part[2:-2]).bold = True
        elif part.startswith("`") and part.endswith("`"):
            r = paragraph.add_run(part[1:-1])
            r.font.name = "Consolas"
            r.font.size = Pt(9.5)
        else:
            paragraph.add_run(part)


def _flush_table(doc: Document, rows: list[list[str]]) -> None:
    if not rows:
        return
    ncol = max(len(r) for r in rows)
    tbl = doc.add_table(rows=0, cols=ncol)
    tbl.style = "Light Grid Accent 1"
    for i, row in enumerate(rows):
        cells = tbl.add_row().cells
        for j in range(ncol):
            cells[j].text = ""
            _add_runs(cells[j].paragraphs[0], row[j] if j < len(row) else "")
            if i == 0:
                for run in cells[j].paragraphs[0].runs:
                    run.bold = True
    doc.add_paragraph()


def _is_table_sep(line: str) -> bool:
    return bool(re.match(r"^\s*\|?[\s:|-]+\|?\s*$", line)) and "-" in line


def _split_row(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [c.strip() for c in line.split("|")]


def _outline(lines: list[str]) -> list[tuple[int, str]]:
    """(level, text) for every ATX heading, skipping fenced-code regions."""
    out, in_code = [], False
    for ln in lines:
        if ln.lstrip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", ln.strip())
        if m:
            out.append((len(m.group(1)), re.sub(r"[*`]", "", m.group(2)).strip()))
    return out


def convert(md_path: Path, docx_path: Path) -> None:
    lines = md_path.read_text(encoding="utf-8").splitlines()
    doc = Document()
    doc.styles["Normal"].font.size = Pt(10.5)

    outline = _outline(lines)
    i = 0
    in_code = False
    first_heading_seen = False
    code_buf: list[str] = []
    tbl_buf: list[list[str]] = []

    # ── cover block: everything before the first heading ──────────────────
    while i < len(lines) and not re.match(r"^#{1,6}\s", lines[i].strip()):
        s = lines[i].strip()
        i += 1
        if not s or s in ("---", "***", "___"):
            continue
        style = "Title" if s.lower() == "software design document" else "Subtitle"
        try:
            p = doc.add_paragraph(style=style)
        except KeyError:
            p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _add_runs(p, s)

    def flush_tbl():
        nonlocal tbl_buf
        _flush_table(doc, tbl_buf)
        tbl_buf = []

    while i < len(lines):
        line = lines[i]

        # fenced code
        if line.lstrip().startswith("```"):
            if in_code:
                p = doc.add_paragraph()
                r = p.add_run("\n".join(code_buf))
                r.font.name = "Consolas"
                r.font.size = Pt(9)
                code_buf = []
            in_code = not in_code
            i += 1
            continue
        if in_code:
            code_buf.append(line)
            i += 1
            continue

        # table: current line has a pipe and the NEXT line is a separator
        if "|" in line and i + 1 < len(lines) and _is_table_sep(lines[i + 1]):
            tbl_buf.append(_split_row(line))
            i += 2  # skip separator
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                tbl_buf.append(_split_row(lines[i]))
                i += 1
            flush_tbl()
            continue

        stripped = line.strip()

        if not stripped:
            i += 1
            continue
        if stripped in ("---", "***", "___"):
            doc.add_paragraph().add_run("—" * 20)
            i += 1
            continue

        m = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if m:
            level = min(len(m.group(1)), 4)
            raw = m.group(2)
            if level == 1 and first_heading_seen:
                doc.add_page_break()
            first_heading_seen = True
            h = doc.add_heading(level=level)
            _add_runs(h, raw)
            i += 1
            # auto-TOC: replace the hand-written list under a "Table of contents"
            # heading with a generated outline (H1 + H2).
            if re.sub(r"[*`]", "", raw).strip().lower() == "table of contents":
                while i < len(lines) and lines[i].strip() not in ("---", "***", "___"):
                    i += 1
                seen_toc = False
                for lvl, text in outline:
                    if not seen_toc:
                        seen_toc = text.lower() == "table of contents"
                        continue
                    if lvl <= 2:
                        p = doc.add_paragraph(style="List Bullet")
                        if lvl == 2:
                            p.paragraph_format.left_indent = Pt(24)
                        _add_runs(p, ("" if lvl == 1 else "– ") + text)
            continue

        if stripped.startswith(">"):
            p = doc.add_paragraph(style="Intense Quote")
            _add_runs(p, stripped.lstrip("> ").strip())
            i += 1
            continue

        m = re.match(r"^(\s*)[-*]\s+(.*)$", line)
        if m:
            p = doc.add_paragraph(style="List Bullet")
            _add_runs(p, m.group(2))
            i += 1
            continue

        m = re.match(r"^(\s*)\d+\.\s+(.*)$", line)
        if m:
            p = doc.add_paragraph(style="List Number")
            _add_runs(p, m.group(2))
            i += 1
            continue

        p = doc.add_paragraph()
        _add_runs(p, stripped)
        i += 1

    doc.save(str(docx_path))
    print(f"wrote {docx_path}  ({docx_path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python docs/md_to_docx.py <in.md> [out.docx]")
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else src.with_suffix(".docx")
    convert(src, dst)
