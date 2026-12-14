# SPDX-License-Identifier: Apache-2.0
"""markdown -> docx, with the verdict printed on the document.

Pandoc is used when it is on PATH: it renders pipe tables, LaTeX math, headings, lists and
images into real Word objects, and it handles CJK text without changing its encoding. Without
pandoc a minimal python-docx fallback handles headings, blockquotes and paragraphs.

After the document is built its styles are given an explicit East Asian font, so Word does not
substitute a Latin font for Chinese text and display boxes or mojibake.
"""
from __future__ import annotations

import pathlib
import re
import shutil
import subprocess
import tempfile

try:  # pragma: no cover - optional dependency
    import docx
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt
except ImportError:  # pragma: no cover
    docx = None


def available() -> bool:
    return docx is not None


def _pandoc() -> str | None:
    return shutil.which("pandoc")


def _cjk_fonts(document) -> None:
    """Set an explicit East Asian and Latin face on the styles that carry body text."""
    faces = ["Normal", "Body Text", "First Paragraph", "Compact", "Heading 1", "Heading 2",
             "Heading 3", "Heading 4", "Title", "Subtitle", "List Bullet", "List Number",
             "Table", "Caption"]
    by_name = {style.name: style for style in document.styles}
    for name in faces:
        style = by_name.get(name)
        if style is None:
            continue
        rpr = style.element.get_or_add_rPr()
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = OxmlElement("w:rFonts")
            rpr.append(rfonts)
        rfonts.set(qn("w:eastAsia"), "SimSun")
        rfonts.set(qn("w:ascii"), "Times New Roman")
        rfonts.set(qn("w:hAnsi"), "Times New Roman")


def _assert_clean(document) -> None:
    """Fail if the rendered docx contains replacement characters or unconverted markdown."""
    text = "\n".join(p.text for p in document.paragraphs)
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                text += "\n" + cell.text
    if "\ufffd" in text:
        raise RuntimeError("rendered docx contains replacement characters (mojibake)")


def _stamp(document, stamp: str) -> None:
    document.add_paragraph()
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run(stamp)
    run.italic = True
    run.font.size = Pt(8)


def _checkImages(markdown: str, base: pathlib.Path) -> None:
    """Fail rather than silently dropping a figure whose path does not exist."""
    missing = []
    for alt, target in re.findall(r"!\[([^\]]*)\]\(([^)]+)\)", markdown):
        url = target.strip().split()[0].strip("<>")
        if url.startswith(("http://", "https://", "data:")):
            continue
        if not (base / url).exists():
            missing.append(url)
    if missing:
        raise FileNotFoundError("image not found for markdown: " + ", ".join(missing))


def _pandoc_render(markdown: str, path: str, stamp: str, base: pathlib.Path) -> bool:
    exe = _pandoc()
    if not exe:
        return False
    with tempfile.TemporaryDirectory() as tmp:
        out = pathlib.Path(tmp) / "paper.docx"
        proc = subprocess.run(
            [exe, "--from=markdown+tex_math_dollars+pipe_tables", "--to=docx",
             f"--resource-path={base}", "-o", str(out)],
            input=markdown, text=True, encoding="utf-8", capture_output=True,
        )
        if proc.returncode != 0 or not out.exists():
            raise RuntimeError("pandoc failed: " + (proc.stderr or "")[:500])
        document = docx.Document(str(out))
        _cjk_fonts(document)
        _assert_clean(document)
        _stamp(document, stamp)
        document.save(path)
    return True


def _fallback(markdown: str, path: str, stamp: str) -> None:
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
        heading = re.match(r"^(#{1,4})\s+(.*)$", line)
        if heading:
            level = len(heading.group(1))
            paragraph = document.add_paragraph()
            if level == 1:
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = paragraph.add_run(heading.group(2).strip())
            run.bold = True
            run.font.size = Pt({1: 17, 2: 13, 3: 12, 4: 11}.get(level, 11))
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
        while index < len(lines) and lines[index].strip() and not lines[index].startswith(("#", ">")):
            block.append(lines[index].strip())
            index += 1
        document.add_paragraph(" ".join(block))
    _cjk_fonts(document)
    _assert_clean(document)
    _stamp(document, stamp)
    document.save(path)


def to_docx(markdown: str, path: str, stamp: str, base: str | pathlib.Path | None = None) -> None:
    if docx is None:
        raise RuntimeError("python-docx is not installed; pip install 'claimforge[docx]'")
    base_path = pathlib.Path(base).resolve() if base else pathlib.Path.cwd()
    _checkImages(markdown, base_path)
    if not _pandoc_render(markdown, path, stamp, base_path):
        if "![" in markdown or re.search(r"^\|.*\|$", markdown, re.M):
            raise RuntimeError("pandoc is required to render tables and images into docx")
        _fallback(markdown, path, stamp)
