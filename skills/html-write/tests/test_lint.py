import subprocess
import sys
from pathlib import Path

LINT = Path(__file__).resolve().parents[1] / "scripts" / "lint.py"


def section(body, sid="intro"):
    return (
        f'<section id="{sid}"><h2>제목</h2>'
        '<div class="key"><ul><li>핵심 요점</li></ul></div>'
        f"{body}</section>"
    )


def run(tmp_path, html):
    f = tmp_path / "doc.html"
    f.write_text(html, encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(LINT), str(f)], capture_output=True, text=True
    )


def assert_clean(r):
    assert r.returncode == 0, r.stdout + r.stderr


def assert_flagged(r, text):
    assert r.returncode == 1, r.stdout + r.stderr
    assert text in r.stdout


# ---------- 문장 종결 ----------

def test_noun_ending_passes(tmp_path):
    assert_clean(run(tmp_path, section("<ul><li>패딩 불필요</li><li>병렬 처리 가능</li></ul>")))


def test_im_eum_ham_endings_pass(tmp_path):
    body = "<ul><li>블록 단위로 처리함</li><li>순서가 바뀜</li><li>값이 같음</li><li>표준 알고리즘임</li></ul>"
    assert_clean(run(tmp_path, section(body)))


def test_nouns_ending_in_yo_pass(tmp_path):
    body = "<ul><li>패딩 필요</li><li>키 길이가 중요</li><li>세 단계 요약</li></ul>"
    assert_clean(run(tmp_path, section(body)))


def test_nouns_ending_in_da_pass(tmp_path):
    body = "<ul><li>익명 함수 = 람다</li><li>AWS 서버리스 함수 = AWS 람다</li></ul>"
    assert_clean(run(tmp_path, section(body)))


def test_da_ending_is_flagged(tmp_path):
    assert_flagged(run(tmp_path, section("<ul><li>블록 단위로 처리한다</li></ul>")), "블록 단위로 처리한다")


def test_da_ending_with_period_is_flagged(tmp_path):
    assert_flagged(run(tmp_path, section("<ul><li>블록 단위로 처리된다.</li></ul>")), "처리된다.")


def test_seumnida_is_flagged(tmp_path):
    assert_flagged(run(tmp_path, section("<ul><li>블록 단위로 처리합니다</li></ul>")), "처리합니다")


def test_haeyo_is_flagged(tmp_path):
    assert_flagged(run(tmp_path, section("<ul><li>블록 단위로 처리해요</li></ul>")), "처리해요")


def test_mid_line_sentence_end_is_flagged(tmp_path):
    body = "<ul><li>입력을 받는다. 출력은 블록 하나</li></ul>"
    assert_flagged(run(tmp_path, section(body)), "입력을 받는다.")


def test_text_before_nested_list_is_checked(tmp_path):
    body = "<ul><li>두 가지가 있다<ul><li>연결 방식</li></ul></li></ul>"
    assert_flagged(run(tmp_path, section(body)), "두 가지가 있다")


def test_table_cell_is_checked(tmp_path):
    body = "<table><tr><td>순차로 처리한다</td></tr></table>"
    assert_flagged(run(tmp_path, section(body)), "순차로 처리한다")


def test_heading_is_checked(tmp_path):
    body = "<h3>왜 필요한가</h3><h3>순서가 중요하다</h3>"
    assert_flagged(run(tmp_path, section(body)), "순서가 중요하다")


def test_violation_reports_line_number(tmp_path):
    html = section("<ul>\n<li>패딩 불필요</li>\n<li>처리한다</li>\n</ul>")
    r = run(tmp_path, html)
    assert_flagged(r, "3행")


# ---------- 검사 제외 영역 ----------

def test_code_and_pre_are_ignored(tmp_path):
    body = "<ul><li><code>return 값이다</code></li></ul><pre><code>// 값을 반환한다</code></pre>"
    assert_clean(run(tmp_path, section(body)))


def test_eq_block_is_ignored(tmp_path):
    assert_clean(run(tmp_path, section('<pre class="eq">C = E(P)   ← 암호화한다</pre>')))


def test_mermaid_is_ignored(tmp_path):
    assert_clean(run(tmp_path, section('<pre class="mermaid">flowchart LR\n  A["요청한다"] --&gt; B</pre>')))


def test_svg_text_is_ignored(tmp_path):
    body = '<figure><svg viewBox="0 0 10 10"><text>입력한다</text></svg><figcaption>입력 흐름</figcaption></figure>'
    assert_clean(run(tmp_path, section(body)))


def test_script_is_ignored(tmp_path):
    assert_clean(run(tmp_path, section("<script>const msg = '계산한다';</script>")))


def test_blockquote_is_ignored(tmp_path):
    assert_clean(run(tmp_path, section("<blockquote>원문에는 이렇게 적혀 있다.</blockquote>")))


def test_only_main_is_checked_in_full_document(tmp_path):
    html = (
        "<!DOCTYPE html><html><head><title>문서다</title></head><body>"
        '<button>다크 모드로 바꾼다</button>'
        f"<main>{section('<ul><li>패딩 불필요</li></ul>')}</main></body></html>"
    )
    assert_clean(run(tmp_path, html))


# ---------- 구조 ----------

def test_section_without_id_is_flagged(tmp_path):
    html = '<section><h2>제목</h2><div class="key"><ul><li>요점</li></ul></div></section>'
    assert_flagged(run(tmp_path, html), "id")


def test_section_without_key_box_is_flagged(tmp_path):
    html = '<section id="a"><h2>제목</h2><ul><li>요점</li></ul></section>'
    assert_flagged(run(tmp_path, html), "핵심 박스")


def test_paragraph_is_flagged(tmp_path):
    assert_flagged(run(tmp_path, section("<p>설명 문단</p>")), "<p>")


def test_subtitle_paragraph_passes(tmp_path):
    html = '<header><h1>제목</h1><p class="sub">Subtitle · 부제</p></header>' + section("")
    assert_clean(run(tmp_path, html))


def test_style_block_is_flagged(tmp_path):
    assert_flagged(run(tmp_path, section("<style>.x { color: red }</style>")), "<style>")
