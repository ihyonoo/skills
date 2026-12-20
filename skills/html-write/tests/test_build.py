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


def test_main_in_fragment_is_rejected(tmp_path):
    frag = GOOD.replace("<section", "<main><section", 1) + "</main>"
    r, out = run(tmp_path, frag)
    assert r.returncode == 1
    assert not out.exists()


def test_full_document_as_fragment_is_checked_outside_main(tmp_path):
    frag = (
        "<!DOCTYPE html><html><head><style>body{background:#000}</style></head><body>"
        "<header><h1>T</h1></header><p>요약 문단이다.</p><main>"
        '<section id="a"><h2>제목</h2><div class="key"><ul><li>요점</li></ul></div></section>'
        "</main></body></html>"
    )
    r, out = run(tmp_path, frag)
    assert r.returncode == 1
    assert "<style> 사용" in r.stdout
    assert not out.exists()


def test_body_placeholder_in_title_is_not_expanded(tmp_path):
    frag = GOOD.replace("블록 암호 <code>&amp;</code> 운영 모드", "Mustache {{BODY}} 자리")
    r, out = run(tmp_path, frag)
    assert r.returncode == 0, r.stdout
    html = out.read_text(encoding="utf-8")
    assert "<title>Mustache {{BODY}} 자리</title>" in html
    assert html.count('id="intro"') == 1


def test_line_break_in_title_becomes_space(tmp_path):
    frag = GOOD.replace("블록 암호 <code>&amp;</code> 운영 모드", "블록 암호<br>운영 모드")
    r, out = run(tmp_path, frag)
    assert "<title>블록 암호 운영 모드</title>" in out.read_text(encoding="utf-8")


def test_empty_h1_is_reported_as_empty(tmp_path):
    frag = GOOD.replace("블록 암호 <code>&amp;</code> 운영 모드", " ")
    r, out = run(tmp_path, frag)
    assert r.returncode == 1
    assert "비어 있음" in r.stdout
    assert not out.exists()


def test_output_path_must_be_html_file(tmp_path):
    (tmp_path / "notes").mkdir()
    r, _ = run(tmp_path, GOOD, out_name="notes")
    assert r.returncode == 1
    assert ".html" in r.stdout
    assert not (tmp_path / "notes-2").exists()


def test_tilde_in_output_path_is_expanded(tmp_path):
    frag = tmp_path / "body.html"
    frag.write_text(GOOD, encoding="utf-8")
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}
    r = subprocess.run(
        [sys.executable, str(BUILD), str(frag), "~/공부 노트/a.html"],
        capture_output=True, text=True, env=env, cwd=tmp_path,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert (tmp_path / "공부 노트" / "a.html").exists()


def test_id_colliding_with_template_is_rejected(tmp_path):
    r, out = run(tmp_path, GOOD.replace('id="intro"', 'id="arrow"'))
    assert r.returncode == 1
    assert "id 중복: arrow" in r.stdout
    assert not out.exists()


def test_stray_main_end_tag_is_rejected(tmp_path):
    second = GOOD.split("</header>", 1)[1].replace('id="intro"', 'id="next"')
    r, out = run(tmp_path, GOOD + "</main>" + second)
    assert r.returncode == 1
    assert "</main>" in r.stdout
    assert not out.exists()
