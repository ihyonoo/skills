import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "comment.py"

CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""

RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"></Relationships>"""

DOCUMENT = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>hi</w:t></w:r></w:p></w:body></w:document>"""


@pytest.fixture
def unpacked(tmp_path):
    d = tmp_path / "unpacked"
    (d / "word" / "_rels").mkdir(parents=True)
    (d / "[Content_Types].xml").write_text(CONTENT_TYPES)
    (d / "word" / "_rels" / "document.xml.rels").write_text(RELS)
    (d / "word" / "document.xml").write_text(DOCUMENT)
    return d


def run(unpacked, tmp_path, git_name, *extra):
    # 전역 git 설정을 격리한다
    cfg = tmp_path / "gitconfig"
    cfg.write_text(f"[user]\n\tname = {git_name}\n" if git_name else "")
    env = {**os.environ, "GIT_CONFIG_GLOBAL": str(cfg), "GIT_CONFIG_NOSYSTEM": "1", "HOME": str(tmp_path)}
    subprocess.run([sys.executable, str(SCRIPT), str(unpacked), "note", *extra],
                   check=True, capture_output=True, text=True, cwd=tmp_path, env=env)
    xml = (unpacked / "word" / "comments.xml").read_text()
    return re.search(r'w:author="([^"]*)"', xml).group(1), re.search(r'w:initials="([^"]*)"', xml).group(1)


def test_default_author_is_git_user_name(unpacked, tmp_path):
    assert run(unpacked, tmp_path, "Test User") == ("Test User", "TU")


def test_default_author_without_git_name(unpacked, tmp_path):
    assert run(unpacked, tmp_path, None) == ("Author", "A")


def test_explicit_author_wins(unpacked, tmp_path):
    assert run(unpacked, tmp_path, "Test User", "--author", "Kim", "--initials", "K") == ("Kim", "K")
