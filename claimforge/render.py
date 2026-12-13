# SPDX-License-Identifier: Apache-2.0
"""markdown -> docx, with the verdict printed on the document.

The renderer is deliberately poor: headings, paragraphs, blockquotes and a stamp. A paper compiler
should not be a layout engine; the journal template is the layout engine.
"""
from __future__ import annotations

import re

try:  # pragma: no cover - optional dependency
    import docx
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt
except ImportError:  # pragma: no cover
    docx = None


def available() -> bool:
    return docx is not None


def to_docx(markdown: str, path: str, stamp: str) -> None:
    if docx is None:
        raise RuntimeError("python-docx is not installed; pip install 'claimforge[docx]'")

    document = docx.Document()
    normal = document.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(11)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.25

    lines = markdown.split("\n")
    index = 0
    while index < len(lines):
        line = lines[index].rstrip()
        if not line:
            index += 1
            continue

        if line.startswith("# ") and not line.startswith("## "):
            paragraph = document.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = paragraph.add_run(line[2:].strip())
            run.bold = True
            run.font.size = Pt(17)
            index += 1
            continue

        if line.startswith("## "):
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.space_before = Pt(14)
            run = paragraph.add_run(line[3:].strip())
            run.bold = True
            run.font.size = Pt(13)
            index += 1
            continue

        if line.startswith(">"):
            note = []
            while index < len(lines) and lines[index].startswith(">"):
                note.append(lines[index].lstrip("> ").strip())
                index += 1
            paragraph = document.add_paragraph(re.sub(r"\*([^*]+)\*", r"\1", " ".join(note)))
            for run in paragraph.runs:
                run.italic = True
                run.font.size = Pt(9)
            continue

        block = [line]
        index += 1
        while index < len(lines) and lines[index].strip() and not lines[index].startswith("#"):
            block.append(lines[index].strip())
            index += 1
        document.add_paragraph(" ".join(block))

    document.add_paragraph()
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run(stamp)
    run.italic = True
    run.font.size = Pt(8)
    document.save(path)
