# SPDX-License-Identifier: AGPL-3.0-or-later
"""The docx renderer must keep tables, figures, math and CJK text intact."""
from __future__ import annotations

import base64
import shutil

import pytest

from claimforge.render import to_docx

docx = pytest.importorskip("docx")

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII="
)


@pytest.mark.skipif(shutil.which("pandoc") is None, reason="pandoc not installed")
def test_tables_images_and_cjk_survive_rendering(tmp_path):
    (tmp_path / "fig.png").write_bytes(PNG)
    md = (
        "# 论文题目\n\n"
        "正文有 **粗体** 与公式 $F=R/(1+R)$。\n\n"
        "| 列 | 值 |\n|---|---|\n| 甲 | 1 |\n\n"
        "![图 1 示意](fig.png)\n"
    )
    out = tmp_path / "paper.docx"
    to_docx(md, str(out), "audited: PASS", base=tmp_path)
    d = docx.Document(str(out))
    assert len(d.tables) == 1
    assert len(d.inline_shapes) == 1
    text = "\n".join(p.text for p in d.paragraphs)
    assert "论文题目" in text
    assert "\ufffd" not in text
    assert "|" not in text


def test_missing_image_fails_loudly(tmp_path):
    with pytest.raises(FileNotFoundError):
        to_docx("![图](missing.png)\n", str(tmp_path / "paper.docx"), "stamp", base=tmp_path)
