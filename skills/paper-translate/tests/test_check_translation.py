import subprocess
import sys
from pathlib import Path

import pymupdf
import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_translation.py"
A4 = (595, 842)


# ---------- 시험용 PDF 도구 ----------

def make_pdf(path, pages, size=A4, embed=True):
    """쪽마다 글 줄 목록을 받아 PDF를 만든다. embed=False면 한글 글꼴을 넣지 않는다"""
    doc = pymupdf.open()
    sizes = size if isinstance(size, list) else [size] * len(pages)
    for lines, (width, height) in zip(pages, sizes):
        page = doc.new_page(width=width, height=height)
        if embed:
            page.insert_font(fontname="ko", fontbuffer=pymupdf.Font("korea").buffer)
        for i, line in enumerate(lines):
            page.insert_text((72, 90 + 20 * i), line, fontname="ko" if embed else "korea", fontsize=10)
    doc.save(path)
    return path


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True)


@pytest.fixture
def check(tmp_path):
    """원본 쪽 목록과 번역 쪽 목록으로 검사를 돌린다"""
    def _check(src, dst, src_opts=None, dst_opts=None):
        a = make_pdf(tmp_path / "a.pdf", src, **(src_opts or {}))
        b = make_pdf(tmp_path / "b.pdf", dst, **(dst_opts or {}))
        return run(a, b)
    return _check


# 가장 긴 줄과 맨 아래 줄이 원본의 글 영역을 정한다
EN = [["We propose a method [1] in 1976.",
       "We describe the method and prove that it is correct for every message that is below the modulus.",
       *[""] * 25, "Manuscript received by the editors."],
      ["The key has 200 digits (5)."]]
KO = [["우리는 1976년에 방법을 제안한다 [1]."], ["키는 200자리이다 (5)."]]


# ---------- 위반 ----------

def test_matching_translation_passes(check):
    r = check(EN, KO)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "위반 0건, 확인 0건" in r.stdout


def test_page_count_mismatch_is_violation(check):
    r = check(EN, KO + [["남는 쪽"]])
    assert r.returncode == 1
    assert "쪽 수" in r.stdout


def test_page_size_mismatch_is_violation(check):
    r = check(EN, KO, dst_opts={"size": (612, 792)})
    assert r.returncode == 1
    assert "쪽 크기" in r.stdout


def test_scan_with_varying_page_sizes_accepts_one_size_within_range(check):
    scan = {"size": [(587, 803), (640, 792)]}
    assert "쪽 크기" not in check(EN, KO, src_opts=scan, dst_opts={"size": (612, 800)}).stdout
    assert "쪽 크기" in check(EN, KO, src_opts=scan, dst_opts={"size": (500, 800)}).stdout


def test_size_mixed_from_different_source_pages_is_violation(check):
    scan = {"size": [(595, 842), (842, 595)]}
    assert "쪽 크기" in check(EN, KO, src_opts=scan, dst_opts={"size": (842, 842)}).stdout


def test_blank_translated_page_is_violation(check):
    r = check(EN, [KO[0], []])
    assert r.returncode == 1
    assert "2쪽 빈 쪽" in r.stdout


def test_page_with_only_light_text_is_not_blank(tmp_path):
    src = make_pdf(tmp_path / "a.pdf", EN[:1])
    doc = pymupdf.open()
    doc.new_page(width=A4[0], height=A4[1]).insert_text((72, 90), "Figure", fontsize=14, color=(0.7, 0.7, 0.7))
    doc.save(tmp_path / "b.pdf")
    assert "빈 쪽" not in run(src, tmp_path / "b.pdf").stdout


def test_typesetting_failure_message_is_violation(check):
    r = check([["A one-page paper."]], [["넘침: 1쪽"]])
    assert r.returncode == 1
    assert "조판 실패" in r.stdout


def test_font_not_embedded_is_violation(check):
    r = check(EN, KO, dst_opts={"embed": False})
    assert r.returncode == 1
    assert "글꼴" in r.stdout


def test_glyph_missing_from_font_is_violation(check):
    r = check(EN, [["우리는 1976년에 𝔸 제안한다 [1]."], KO[1]])
    assert r.returncode == 1
    assert "깨진 글자" in r.stdout


def test_line_past_original_text_area_is_violation(check):
    wide = "한 줄이 원본의 글 영역을 벗어나 오른쪽으로 길게 삐져나간다 " + "그래서 고쳐야 한다 " * 2
    r = check(EN, [KO[0], KO[1] + [wide]])
    assert r.returncode == 1
    assert "2쪽 글 영역 넘침" in r.stdout and "한 줄이" in r.stdout


# ---------- 확인 ----------

def make_scan(path, pages):
    """글을 그림으로만 남기고 글자로는 쪽 번호만 인식된 스캔본"""
    printed = pymupdf.open(make_pdf(path.with_suffix(".print.pdf"), pages))
    doc = pymupdf.open()
    for n, source in enumerate(printed, 1):
        page = doc.new_page(width=source.rect.width, height=source.rect.height)
        page.insert_image(page.rect, pixmap=source.get_pixmap(dpi=100))
        page.insert_text((300, 60), str(n), fontsize=8, render_mode=3)
    doc.save(path)
    return path


def test_scan_with_unrecognized_body_uses_printed_area(tmp_path):
    src = make_scan(tmp_path / "scan.pdf", EN)
    r = run(src, make_pdf(tmp_path / "ko.pdf", KO))
    assert r.returncode == 0, r.stdout + r.stderr


def test_line_past_printed_area_of_scan_is_violation(tmp_path):
    src = make_scan(tmp_path / "scan.pdf", EN)
    r = run(src, make_pdf(tmp_path / "ko.pdf", [KO[0] + [""] * 34 + ["아래로 넘친 줄"], KO[1]]))
    assert r.returncode == 1
    assert "글 영역 넘침: 아래로 넘친 줄" in r.stdout


def test_tall_glyph_box_without_ink_outside_is_not_overflow(tmp_path):
    """근호처럼 글꼴 상자만 크고 보이는 모양은 영역 안에 있는 글자"""
    src = make_pdf(tmp_path / "a.pdf", EN)
    doc = pymupdf.open(make_pdf(tmp_path / "b.pdf", KO))
    doc[0].insert_text((72, 630), ".", fontname="ko", fontsize=80)
    doc.save(tmp_path / "c.pdf")
    r = run(src, tmp_path / "c.pdf")
    assert r.returncode == 0, r.stdout + r.stderr


def test_number_moved_to_other_page_is_reported_as_shift(check):
    r = check(EN, [KO[0] + ["키는 200자리이다 (5)."], ["다음 내용"]])
    assert r.returncode == 0
    assert "쪽 밀림" in r.stdout
    assert "(5)" in r.stdout and "2쪽 → 1쪽" in r.stdout


def test_number_missing_everywhere_is_reported_as_omission(check):
    r = check(EN, [KO[0], ["키는 길다 (5)."]])
    assert "누락" in r.stdout and "200" in r.stdout


def test_untranslated_sentence_is_reported(check):
    left = "This sentence was left in English by the translator today"
    r = check(EN, [KO[0], KO[1] + [left]])
    assert "번역 안 된 영어" in r.stdout


def test_short_english_gloss_is_not_reported_as_untranslated(check):
    r = check(EN, [KO[0], KO[1] + ["트랩도어 일방향 함수(trap-door one-way function)"]])
    assert r.returncode == 0, r.stderr
    assert "번역 안 된 영어" not in r.stdout


def test_references_may_stay_in_english(check):
    ref = "Diffie and Hellman New directions in cryptography IEEE Transactions on Information Theory"
    r = check([EN[0], EN[1] + [ref]], [KO[0], KO[1] + ["참고문헌", ref]])
    assert r.returncode == 0, r.stderr
    assert "번역 안 된 영어" not in r.stdout


def test_appendix_after_references_is_still_checked(check):
    left = "This appendix sentence was left in English by the translator"
    r = check(EN, [KO[0], KO[1] + ["참고문헌", "부록 A", left]])
    assert "번역 안 된 영어" in r.stdout


@pytest.mark.parametrize("heading", ["A. 부록", "Appendix A", "VII 부록"])
def test_numbered_appendix_after_references_is_still_checked(check, heading):
    left = "This appendix sentence was left in English by the translator"
    assert "번역 안 된 영어" in check(EN, [KO[0], KO[1] + ["참고문헌", heading, left]]).stdout


def test_reference_title_starting_with_appendix_words_stays_excluded(check):
    title = "An Appendix to the Theory of Economic Growth and Development"
    assert "번역 안 된 영어" not in check(EN, [KO[0], KO[1] + ["참고문헌", title]]).stdout


def test_math_symbols_are_not_reported_as_english(check):
    r = check(EN, [KO[0], KO[1] + ["K K K K K K K K K K", "i j Xi Xj i j Xi Xj i j Xi"]])
    assert r.returncode == 0, r.stderr
    assert "번역 안 된 영어" not in r.stdout


def test_gloss_in_abstract_and_body_is_allowed(check):
    gloss = "공개키(public key)"
    r = check(EN, [KO[0] + [gloss], KO[1] + [gloss]])
    assert r.returncode == 0, r.stderr
    assert "병기 반복" not in r.stdout


def test_gloss_repeated_three_times_is_reported(check):
    gloss = "공개키(public key)"
    r = check(EN, [KO[0] + [gloss], KO[1] + [gloss, gloss]])
    assert "병기 반복" in r.stdout and "public key: 1, 2, 2쪽" in r.stdout


# ---------- 나란히 비교 ----------

def test_pairs_writes_one_image_per_page(tmp_path):
    a, b = make_pdf(tmp_path / "a.pdf", EN), make_pdf(tmp_path / "b.pdf", KO)
    run(a, b, "--pairs", tmp_path / "pairs")
    images = sorted((tmp_path / "pairs").glob("*.png"))
    assert [p.name for p in images] == ["pair-01.png", "pair-02.png"]
    pix = pymupdf.Pixmap(str(images[0]))
    assert pix.width > pix.height


def test_pairs_shows_rotated_pages(tmp_path):
    # 글이 쪽 아래쪽에만 있어 회전을 놓치면 통째로 잘린다
    doc = pymupdf.open(make_pdf(tmp_path / "a.pdf", [[""] * 34 + ["Text near the bottom."]]))
    doc[0].set_rotation(90)
    doc.save(tmp_path / "r.pdf")
    r = run(tmp_path / "r.pdf", tmp_path / "r.pdf", "--pairs", tmp_path / "pairs")
    assert "글 영역 넘침" not in r.stdout
    pix = pymupdf.Pixmap(str(tmp_path / "pairs" / "pair-01.png"))
    dark = [i // pix.n % pix.width for i, v in enumerate(pix.samples) if v < 128]
    # 왼쪽 절반(원본)과 오른쪽 절반(번역)에 모두 글이 보인다
    assert min(dark, default=pix.width) < pix.width / 2 < max(dark, default=0)


@pytest.mark.parametrize("x", [100, 500])
def test_rotated_page_with_cropbox_matches_same_looking_page(tmp_path, x):
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=800)
    page.insert_text((x, 700), "Hello", fontsize=14)
    page.set_cropbox(pymupdf.Rect(50, 50, 550, 750))
    page.set_rotation(90)
    doc.save(tmp_path / "a.pdf")
    # 보이는 모양이 같고 회전 정보가 없는 쪽
    flat = pymupdf.open()
    page = flat.new_page(width=700, height=500)
    page.insert_font(fontname="ko", fontbuffer=pymupdf.Font("korea").buffer)
    page.insert_text((750 - 700, x - 50), "Hello", fontname="ko", fontsize=14, rotate=270)
    flat.save(tmp_path / "b.pdf")
    r = run(tmp_path / "a.pdf", tmp_path / "b.pdf", "--pairs", tmp_path / "pairs")
    assert r.returncode == 0, r.stdout + r.stderr
    pix = pymupdf.Pixmap(str(tmp_path / "pairs" / "pair-01.png"))
    dark = [i // pix.n % pix.width for i, v in enumerate(pix.samples) if v < 128]
    assert min(dark, default=pix.width) < pix.width / 2 < max(dark, default=0)


def test_pairs_removes_images_of_previous_run(tmp_path):
    long, short = make_pdf(tmp_path / "a.pdf", EN), make_pdf(tmp_path / "b.pdf", EN[:1])
    run(long, long, "--pairs", tmp_path / "pairs")
    for name in ("2024.png", "pair-notes.png"):
        (tmp_path / "pairs" / name).touch()
    run(short, short, "--pairs", tmp_path / "pairs")
    assert sorted(f.name for f in (tmp_path / "pairs").iterdir()) == ["2024.png", "pair-01.png", "pair-notes.png"]


@pytest.mark.parametrize("kind", ["empty", "locked", "broken"])
def test_unreadable_pdf_exits_with_message(tmp_path, kind):
    good, bad = make_pdf(tmp_path / "a.pdf", EN), tmp_path / "bad.pdf"
    if kind == "locked":
        pymupdf.open(good).save(bad, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")
    else:
        bad.write_bytes(b"" if kind == "empty" else b"not a pdf")
    r = run(bad, good)
    assert r.returncode == 2
    assert "bad.pdf" in r.stderr and "Traceback" not in r.stderr


def test_missing_file_exits_with_message(tmp_path):
    a = make_pdf(tmp_path / "a.pdf", EN)
    r = run(a, tmp_path / "none.pdf")
    assert r.returncode == 2
    assert "none.pdf" in r.stderr
