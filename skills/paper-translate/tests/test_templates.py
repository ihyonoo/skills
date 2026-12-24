"""조판 틀이 실제 도구로 쪽 경계를 지키고 쪽을 채우는지 본다. 도구가 없으면 건너뛴다"""
import re
import shutil
import subprocess
from pathlib import Path

import pymupdf
import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
CHROME = next((c for c in (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    shutil.which("google-chrome"), shutil.which("chromium"),
) if c and Path(c).exists()), None)
SENTENCE = "공개키 암호시스템(public-key cryptosystem)에서 각 사용자는 암호화 절차 E를 공개 파일에 올려 둔다. "


def bottom(page):
    """쪽 번호를 뺀 마지막 줄의 아래쪽 위치"""
    return max(b[3] for b in page.get_text("blocks") if re.search("[가-힣]", b[4]))


def plain(page):
    return re.sub(r"\s", "", page.get_text())


@pytest.mark.skipif(not shutil.which("tectonic"), reason="tectonic 없음")
def test_latex_breaks_at_source_page_and_fills_page(tmp_path):
    shutil.copy(SCRIPTS / "korean.tex", tmp_path)
    # 한 쪽은 41줄. 첫 쪽은 39줄, 둘째 쪽은 36줄이라 줄 간격을 늘려야 찬다
    paragraphs = "\n\n".join([SENTENCE * 5] * 5)
    (tmp_path / "t.tex").write_text(
        "\\documentclass[12pt,a4paper]{article}\n\\input{korean}\n\\begin{document}\n"
        + paragraphs + "\n\n" + SENTENCE * 2 + "\n\n경계 앞 문장이다. \\srcpage 경계 뒤 문장이다.\n\n"
        + paragraphs + "\n\n\\srcpage 셋째 쪽이다.\n\\end{document}\n")
    subprocess.run(["tectonic", "--keep-logs", "t.tex"], cwd=tmp_path, check=True, capture_output=True)
    doc = pymupdf.open(tmp_path / "t.pdf")
    assert len(doc) == 3
    # 표시가 있는 줄까지만 앞 쪽에 남는다
    assert "경계앞" in plain(doc[0]) and "경계앞" not in plain(doc[1])
    assert abs(bottom(doc[0]) - bottom(doc[1])) < 3
    assert "Overfull \\hbox" not in (tmp_path / "t.log").read_text(errors="replace")
    fonts = {f[3].split("+")[-1] for f in doc[0].get_fonts()}
    assert any("KoPubWorldBatang" in f for f in fonts), fonts


def render_html(tmp_path, pages):
    html = (SCRIPTS / "pages.html").read_text()
    sections = "".join(f'<section class="page"><div class="body">{p}</div></section>' for p in pages)
    (tmp_path / "t.html").write_text(html.replace("<!-- 쪽 -->", sections))
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", f"--user-data-dir={tmp_path}/profile",
                    "--no-pdf-header-footer", "--virtual-time-budget=10000",
                    f"--print-to-pdf={tmp_path}/t.pdf", (tmp_path / "t.html").as_uri()],
                   check=True, capture_output=True, timeout=120)
    return pymupdf.open(tmp_path / "t.pdf")


@pytest.mark.skipif(not CHROME, reason="Chrome 없음")
def test_html_fits_each_source_page_on_one_page(tmp_path):
    paragraph = f"<p>{SENTENCE * 5}</p>"
    doc = render_html(tmp_path, [paragraph * 14, paragraph * 15])
    assert len(doc) == 2
    # 내용 길이가 달라도 두 쪽 모두 아래까지 찬다
    assert abs(bottom(doc[0]) - bottom(doc[1])) < 16  # 한 줄
    assert any("KoPubWorldBatang" in f[3] for f in doc[0].get_fonts())


@pytest.mark.skipif(not CHROME, reason="Chrome 없음")
def test_html_that_cannot_fit_fails_loudly(tmp_path):
    doc = render_html(tmp_path, [f"<p>{SENTENCE * 5}</p>" * 60, "<p>둘째 쪽</p>"])
    assert len(doc) == 1 and "넘침: 1쪽" in doc[0].get_text()
