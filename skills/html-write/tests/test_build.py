import subprocess
import sys
from pathlib import Path

BUILD = Path(__file__).resolve().parents[1] / "scripts" / "build.py"

GOOD = (
    '<header><h1>블록 암호 <code>&amp;</code> 운영 모드</h1><p class="sub">Modes of Operation</p></header>'
    '<section id="intro"><h2>개요</h2>'
    '<div class="key"><ul><li>블록 암호를 여러 블록에 반복 적용하는 규칙</li></ul></div>'
    "<ul><li>패딩 필요</li></ul></section>"
)


def run(tmp_path, fragment, out_name="문서.html"):
    frag = tmp_path / "body.html"
    frag.write_text(fragment, encoding="utf-8")
    out = tmp_path / out_name
    r = subprocess.run(
        [sys.executable, str(BUILD), str(frag), str(out)], capture_output=True, text=True
    )
    return r, out


def test_builds_document_from_fragment(tmp_path):
    r, out = run(tmp_path, GOOD)
    assert r.returncode == 0, r.stdout + r.stderr
    html = out.read_text(encoding="utf-8")
    assert html.startswith("<!DOCTYPE html>")
    assert '<meta name="generator" content="html-write">' in html
    assert "<li>패딩 필요</li>" in html


def test_body_is_placed_inside_main(tmp_path):
    r, out = run(tmp_path, GOOD)
    html = out.read_text(encoding="utf-8")
    main = html[html.index("<main>"):html.index("</main>")]
    assert 'id="intro"' in main


def test_title_is_h1_text_escaped(tmp_path):
    r, out = run(tmp_path, GOOD)
    html = out.read_text(encoding="utf-8")
    assert "<title>블록 암호 &amp; 운영 모드</title>" in html


def test_prints_written_path(tmp_path):
    r, out = run(tmp_path, GOOD)
    assert r.stdout.strip() == str(out)


def test_existing_file_gets_numbered_suffix(tmp_path):
    (tmp_path / "문서.html").write_text("기존", encoding="utf-8")
    (tmp_path / "문서-2.html").write_text("기존", encoding="utf-8")
    r, out = run(tmp_path, GOOD)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (tmp_path / "문서.html").read_text(encoding="utf-8") == "기존"
    assert r.stdout.strip() == str(tmp_path / "문서-3.html")
    assert (tmp_path / "문서-3.html").exists()


def test_creates_missing_parent_directory(tmp_path):
    r, out = run(tmp_path, GOOD, out_name="notes/문서.html")
    assert r.returncode == 0, r.stdout + r.stderr
    assert out.exists()


def test_missing_h1_fails_without_writing(tmp_path):
    frag = GOOD.replace("<h1>", "<h2>").replace("</h1>", "</h2>")
    r, out = run(tmp_path, frag)
    assert r.returncode == 1
    assert "h1" in r.stdout + r.stderr
    assert not out.exists()


def test_lint_violation_fails_without_writing(tmp_path):
    r, out = run(tmp_path, GOOD.replace("패딩 필요", "패딩이 필요하다"))
    assert r.returncode == 1
    assert "패딩이 필요하다" in r.stdout
    assert not out.exists()
