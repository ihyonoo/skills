import subprocess
import sys
from pathlib import Path

import pytest
from lxml import etree
from pptx import Presentation
from pptx.util import Inches, Pt

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "split_fonts.py"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


@pytest.fixture
def deck(tmp_path):
    """쪽마다 글상자 하나에 run 하나가 있는 덱을 만든다"""
    def make(*texts, lang="en-US", latin=None, ea=None):
        prs = Presentation()
        for text in texts:
            slide = prs.slides.add_slide(prs.slide_layouts[6])
            run = slide.shapes.add_textbox(0, 0, Inches(5), Inches(1)).text_frame.paragraphs[0].add_run()
            run.text, run.font.bold, run.font.size = text, True, Pt(24)
            run._r.get_or_add_rPr().set("lang", lang)
            if latin:
                etree.SubElement(run._r.rPr, f"{A}latin").set("typeface", latin)
            if ea:
                etree.SubElement(run._r.rPr, f"{A}ea").set("typeface", ea)
        path = tmp_path / "deck.pptx"
        prs.save(path)
        return path
    return make


def run(*args):
    r = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True)
    assert "Traceback" not in r.stderr, r.stderr
    return r


def fix(*args):
    r = run(*args)
    assert r.returncode == 0, r.stderr
    return r.stdout


def runs(path, page=1):
    slide = Presentation(path).slides[page - 1]
    return [(r.findtext(f"{A}t"), r.find(f"{A}rPr").get("lang")) for r in slide._element.iter(f"{A}r")]


@pytest.mark.parametrize("text,expected", [
    ("Diffie-Hellman 키 교환", [("Diffie-Hellman ", "en-US"), ("키 교환", "ko-KR")]),
    ("키 분배(Key distribution)의 제약",
     [("키 분배(", "ko-KR"), ("Key distribution)", "en-US"), ("의 제약", "ko-KR")]),
    ("1. TLS 1.3 개요", [("1. TLS 1.3 ", "en-US"), ("개요", "ko-KR")]),
    ("3,072비트 키", [("3,072", "en-US"), ("비트 키", "ko-KR")]),
    ("사용자 100명", [("사용자 ", "ko-KR"), ("100", "en-US"), ("명", "ko-KR")]),
])
def test_splits_korean_and_english(deck, text, expected):
    path = deck(text)
    fix(path)
    assert runs(path) == expected


@pytest.mark.parametrize("text,lang,expected", [("중간자 공격", "en-US", "ko-KR"), ("Forward secrecy", "ko-KR", "en-US"),
                                                ("2027.01.05", "ko-KR", "en-US")])
def test_corrects_language_of_single_script_run(deck, text, lang, expected):
    path = deck(text, lang=lang)
    fix(path)
    assert runs(path) == [(text, expected)]


def test_keeps_run_without_letters(deck):
    path = deck("→", lang="ko-KR")
    fix(path)
    assert runs(path) == [("→", "ko-KR")]


def test_keeps_formatting_on_every_part(deck):
    path = deck("RSA 암호")
    fix(path)
    for r in Presentation(path).slides[0]._element.iter(f"{A}r"):
        assert (r.find(f"{A}rPr").get("b"), r.find(f"{A}rPr").get("sz")) == ("1", "2400")


def test_removes_latin_font_from_korean(deck):
    path = deck("RSA 암호", ea="Arial")
    fix(path)
    korean = [r for r in Presentation(path).slides[0]._element.iter(f"{A}r") if r.findtext(f"{A}t") == "암호"]
    assert korean and korean[0].find(f"{A}rPr/{A}ea") is None


@pytest.mark.parametrize("font", ["맑은 고딕", "Malgun Gothic", "+mn-ea"])
def test_removes_korean_font_from_english_and_numbers(deck, font):
    path = deck("RSA 3072", latin=font)
    fix(path)
    assert [r.find(f"{A}rPr/{A}latin") for r in Presentation(path).slides[0]._element.iter(f"{A}r")] == [None]


def test_keeps_english_font(deck):
    path = deck("RSA 3072", latin="Times New Roman")
    fix(path)
    run = next(Presentation(path).slides[0]._element.iter(f"{A}r"))
    assert run.find(f"{A}rPr/{A}latin").get("typeface") == "Times New Roman"


def test_keeps_korean_font(deck):
    path = deck("RSA 암호", ea="나눔고딕")
    fix(path)
    assert all(r.find(f"{A}rPr/{A}ea").get("typeface") == "나눔고딕"
               for r in Presentation(path).slides[0]._element.iter(f"{A}r"))


def test_pages_option_limits_change(deck):
    path = deck("RSA 암호", "AES 암호")
    fix(path, "--pages", "2")
    assert len(runs(path, 1)) == 1 and len(runs(path, 2)) == 2


@pytest.mark.parametrize("pages", ["2-1", "1-", "0"])
def test_rejects_bad_page_range_without_writing(deck, pages):
    path = deck("RSA 암호", "AES 암호")
    before = path.read_bytes()
    r = run(path, "--pages", pages)
    assert r.returncode == 2 and path.read_bytes() == before


def test_second_run_changes_nothing(deck):
    path = deck("RSA 암호")
    fix(path)
    before = runs(path)
    assert "0곳" in fix(path) and runs(path) == before


def test_unreadable_file_exits_2(tmp_path):
    path = tmp_path / "broken.pptx"
    path.write_text("x")
    r = run(path)
    assert r.returncode == 2 and "broken.pptx" in r.stderr
