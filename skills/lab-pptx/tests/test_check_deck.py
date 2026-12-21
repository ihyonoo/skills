import copy
import subprocess
import sys
from pathlib import Path

import pytest
from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE, PP_PLACEHOLDER
from pptx.util import Inches, Pt

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_deck.py"
SPLIT = SCRIPT.with_name("split_fonts.py")
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
COVER, BODY = 0, 1  # python-pptx 기본 서식의 레이아웃


# ---------- 시험용 덱 도구 ----------

def new_deck():
    """규칙에 맞는 마스터(24/20/16/14, ❖•−)와 표지 한 쪽이 있는 덱"""
    prs = Presentation()
    styles = prs.slide_master._element.find(f"{{{P}}}txStyles")
    styles.find(f"{{{P}}}titleStyle/{{{A}}}lvl1pPr/{{{A}}}defRPr").set("sz", "2400")
    for lv, (char, font, size) in enumerate([("v", "Wingdings", 2000), ("•", "Arial", 1600), ("−", "Arial", 1400)], 1):
        ppr = styles.find(f"{{{P}}}bodyStyle/{{{A}}}lvl{lv}pPr")
        ppr.find(f"{{{A}}}buFont").set("typeface", font)
        ppr.find(f"{{{A}}}buChar").set("char", char)
        ppr.find(f"{{{A}}}defRPr").set("sz", str(size))
    prs.slides.add_slide(prs.slide_layouts[COVER]).shapes.title.text = "키 분배"
    return prs


def add_body(prs, title="1. 키 분배", topic="키 분배 방식", items=((1, "안전한 채널 필요"),), abbr=None):
    s = prs.slides.add_slide(prs.slide_layouts[BODY])
    s.shapes.title.text = title
    s.shapes.title.top, s.shapes.title.left = 0, Inches(0.5)
    s.shapes.title.width, s.shapes.title.height = Inches(5), Inches(0.7)
    tf = s.placeholders[1].text_frame
    tf.text = topic
    for level, text in items:
        p = tf.add_paragraph()
        p.text, p.level = text, level
    if abbr:
        add_text(s, abbr, 9, left=6, top=0.05, width=3.8)
    return s


def add_text(slide, text, size, left=1, top=6, width=8):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(0.3))
    box.text_frame.text = text
    for p in box.text_frame.paragraphs:
        for r in p.runs:
            r.font.size = Pt(size)
    return box


def add_picture(slide, tmp_path, size=(4, 2), top=3):
    img = tmp_path / "pic.png"
    Image.new("RGB", (40, 20), "white").save(img)
    return slide.shapes.add_picture(str(img), Inches(3), Inches(top), Inches(size[0]), Inches(size[1]))


def wrap_like_equation(shape):
    """PowerPoint가 수식이 든 도형을 저장하는 형태(mc:AlternateContent)로 감싼다"""
    mc = "http://schemas.openxmlformats.org/markup-compatibility/2006"
    element = shape._element
    outer = etree.Element(f"{{{mc}}}AlternateContent", nsmap={"mc": mc})
    choice = etree.SubElement(outer, f"{{{mc}}}Choice", Requires="a14",
                              nsmap={"a14": "http://schemas.microsoft.com/office/drawing/2010/main"})
    element.addprevious(outer)
    choice.append(element)


@pytest.fixture
def check(tmp_path):
    def run(prs, *args, split=True):
        path = tmp_path / "deck.pptx"
        prs.save(path)
        if split:  # 실제 절차처럼 검사 전에 한글과 영문을 나눈다
            subprocess.run([sys.executable, str(SPLIT), str(path)], check=True, capture_output=True)
        r = subprocess.run([sys.executable, str(SCRIPT), str(path), *args], capture_output=True, text=True)
        assert r.returncode in (0, 1) and "Traceback" not in r.stderr, r.stderr
        return r.returncode, r.stdout
    return run


# ---------- 통과 ----------

def test_accepts_deck_that_follows_rules(check, tmp_path):
    prs = new_deck()
    s = add_body(prs, items=[(1, "KDC 사용"), (2, "세션 키 분배")], abbr="KDC: Key Distribution Center")
    add_picture(s, tmp_path)
    add_text(s, "[키 분배 시나리오]", 10, top=5.1)
    add_body(prs, title="1. 키 분배(계속)", topic="키 분배 방식(계속)", items=[(1, "KDC의 한계")])
    code, out = check(prs)
    assert (code, "위반" in out.replace("위반 0건", "")) == (0, False), out


# ---------- 글자 크기 ----------

def test_reports_body_size_different_from_default(check):
    prs = new_deck()
    s = add_body(prs)
    s.placeholders[1].text_frame.paragraphs[1].runs[0].font.size = Pt(15)
    code, out = check(prs)
    assert code == 1 and "2쪽 [글자 크기]" in out and "15" in out and "16" in out


def test_reads_size_set_on_paragraph(check):
    prs = new_deck()
    s = add_body(prs)
    s.placeholders[1].text_frame.paragraphs[1].font.size = Pt(12)  # a:pPr/a:defRPr. PowerPoint도 적용함
    code, out = check(prs)
    assert code == 1 and "12pt" in out


def test_size_option_overrides_default(check):
    prs = new_deck()
    s = add_body(prs)
    s.placeholders[1].text_frame.paragraphs[1].runs[0].font.size = Pt(18)
    assert check(prs, "--size", "2단계=18")[0] == 0


def test_expected_size_scales_with_slide_height(check):
    prs = new_deck()
    prs.slide_height, prs.slide_width = Inches(11.25), Inches(15)
    s = add_body(prs)
    s.shapes.title.text_frame.paragraphs[0].runs[0].font.size = Pt(36)
    for p, size in zip(s.placeholders[1].text_frame.paragraphs, (30, 24)):
        p.runs[0].font.size = Pt(size)
    code, out = check(prs)
    assert code == 0, out


@pytest.mark.parametrize("text,size", [("[키 분배 시나리오]", 12), ("KDC: Key Distribution Center", 11)])
def test_reports_caption_and_abbreviation_size(check, text, size):
    prs = new_deck()
    s = add_body(prs, items=[(1, "KDC 사용")])
    if text.startswith("["):
        add_text(s, "KDC: Key Distribution Center", 9, left=6, top=0.05, width=3.8)
        add_text(s, text, size, top=5)
    else:
        add_text(s, text, size, left=6, top=0.05, width=3.8)
    code, out = check(prs)
    assert code == 1 and "[글자 크기]" in out


def test_reports_table_size(check):
    prs = new_deck()
    s = add_body(prs)
    t = s.shapes.add_table(1, 1, Inches(1), Inches(3), Inches(4), Inches(0.5)).table
    t.cell(0, 0).text = "구분"
    t.cell(0, 0).text_frame.paragraphs[0].runs[0].font.size = Pt(14)
    add_text(s, "[비교]", 10, top=4)
    code, out = check(prs)
    assert code == 1 and "표" in out and "12" in out


def test_reports_same_size_problem_once_per_page(check):
    prs = new_deck()
    s = add_body(prs, items=[(1, "항목 하나"), (1, "항목 둘")])
    for p in s.placeholders[1].text_frame.paragraphs[1:]:
        p.runs[0].font.size = Pt(15)
    assert check(prs)[1].count("15pt") == 1


def test_checks_text_box_used_as_body(check):
    prs = new_deck()
    s = add_body(prs)
    box = add_text(s, "키 분배의 한계", 18, top=3)
    ppr = box.text_frame.paragraphs[0]._p.get_or_add_pPr()
    etree.SubElement(ppr, f"{{{A}}}buFont").set("typeface", "Wingdings")
    etree.SubElement(ppr, f"{{{A}}}buChar").set("char", "v")
    code, out = check(prs)
    assert code == 1 and "1단계 18pt" in out


@pytest.mark.parametrize("text", ["❖ 키 분배의 한계", "❖키 분배의 한계"])
def test_reports_typed_bullet_in_text_box(check, text):
    prs = new_deck()
    add_text(add_body(prs), text, 20, top=3)
    code, out = check(prs)
    assert code == 1 and "글자로 입력" in out


def test_lists_page_without_title_placeholder(check):
    prs = new_deck()
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_text(s, "1. 키 분배", 24, top=0)
    code, out = check(prs)
    assert code == 0 and "확인 2쪽 [구조]" in out and "제목" in out


def test_reports_autofit_shrink(check):
    prs = new_deck()
    s = add_body(prs)
    body = s.placeholders[1].text_frame._txBody.find(f"{{{A}}}bodyPr")
    etree.SubElement(body, f"{{{A}}}normAutofit").set("fontScale", "85000")
    code, out = check(prs)
    assert code == 1 and "자동 축소" in out


@pytest.mark.parametrize("scale,shrunk", [("85%", True), ("100%", False), (None, False)])
def test_reads_autofit_scale_written_as_percent(check, scale, shrunk):
    prs = new_deck()
    s = add_body(prs)
    body = s.placeholders[1].text_frame._txBody.find(f"{{{A}}}bodyPr")
    fit = etree.SubElement(body, f"{{{A}}}normAutofit")
    if scale:
        fit.set("fontScale", scale)
    out = check(prs)[1]
    assert ("자동 축소 85%" in out, "자동 축소" in out) == (shrunk, shrunk), out


def test_uses_page_position_of_shapes_in_moved_group(check):
    """그룹을 옮기면 그룹 위치(off)만 바뀌고 안쪽 도형의 좌표는 그룹 좌표계(chOff)에 남는다"""
    prs = new_deck()
    s = add_body(prs)
    group = s.shapes.add_group_shape()
    add_text(group, "Alice", 14, left=6, top=0.1, width=2)
    group._element.find(f"{{{P}}}grpSpPr/{{{A}}}xfrm/{{{A}}}off").set("y", str(Inches(4.5)))
    code, out = check(prs)
    assert code == 0, out


def test_handles_placeholder_without_position(check):
    prs = new_deck()
    s = add_body(prs)
    s.shapes._spTree.append(etree.fromstring(
        f'<p:pic xmlns:p="{P}" xmlns:a="{A}"><p:nvPicPr><p:cNvPr id="50" name="그림 개체 틀"/><p:cNvPicPr/>'
        '<p:nvPr><p:ph type="pic" idx="99"/></p:nvPr></p:nvPicPr><p:blipFill/><p:spPr/></p:pic>'))
    check(prs)


def test_handles_master_without_text_styles(check):
    prs = new_deck()
    add_body(prs)
    master = prs.slide_master._element
    master.remove(master.find(f"{{{P}}}txStyles"))
    check(prs)


def test_checks_shapes_that_contain_equations(check):
    prs = new_deck()
    s = add_body(prs)
    s.placeholders[1].text_frame.paragraphs[1].runs[0].font.size = Pt(15)
    wrap_like_equation(s.placeholders[1])
    code, out = check(prs)
    assert code == 1 and "15pt" in out


def test_reads_only_first_choice_of_alternate_content(check, tmp_path):
    prs = new_deck()
    s = add_body(prs)
    picture = add_picture(s, tmp_path)
    add_text(s, "[키 분배 시나리오]", 10, top=5.1)
    wrap_like_equation(picture)
    outer = picture._element.getparent().getparent()
    second = etree.SubElement(outer, f"{{{MC}}}Choice", Requires="p14",
                              nsmap={"p14": "http://schemas.microsoft.com/office/powerpoint/2010/main"})
    second.append(copy.deepcopy(picture._element))
    rounded = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, 0, Inches(6), Inches(1), Inches(1))
    second.append(rounded._element)
    out = check(prs)[1]
    assert "[캡션]" not in out and "둥근 모서리" not in out, out


# ---------- 글꼴 ----------

def set_run(slide, text, lang, ea=None):
    run = slide.placeholders[1].text_frame.paragraphs[1].runs[0]
    run.text = text
    run._r.get_or_add_rPr().set("lang", lang)
    if ea:
        etree.SubElement(run._r.rPr, f"{{{A}}}ea").set("typeface", ea)


@pytest.mark.parametrize("text,lang", [("Diffie-Hellman 키 교환", "en-US"), ("Diffie-Hellman 키 교환", "ko-KR"),
                                       ("중간자 공격", "en-US"), ("3,072비트", "ko-KR")])
def test_reports_korean_and_english_in_one_run(check, text, lang):
    prs = new_deck()
    set_run(add_body(prs), text, lang)
    code, out = check(prs, split=False)
    assert code == 1 and "2쪽 [글꼴]" in out and "split_fonts.py" in out


def test_checks_fonts_on_cover(check):
    prs = new_deck()
    prs.slides[0].shapes.title.text = "Diffie-Hellman 키 교환"
    code, out = check(prs, split=False)
    assert code == 1 and "1쪽 [글꼴]" in out


def test_reports_latin_font_on_korean(check):
    prs = new_deck()
    set_run(add_body(prs), "중간자 공격", "ko-KR", ea="Arial")
    code, out = check(prs, split=False)
    assert code == 1 and "2쪽 [글꼴]" in out


# ---------- 글머리기호 ----------

def test_reports_wrong_bullet(check):
    prs = new_deck()
    s = add_body(prs)
    ppr = s.placeholders[1].text_frame.paragraphs[1]._p.get_or_add_pPr()
    etree.SubElement(ppr, f"{{{A}}}buFont").set("typeface", "Wingdings")
    etree.SubElement(ppr, f"{{{A}}}buChar").set("char", "ü")
    code, out = check(prs)
    assert code == 1 and "2쪽 [글머리기호]" in out


def test_reports_fourth_level(check):
    prs = new_deck()
    add_body(prs, items=[(1, "항목"), (2, "설명"), (3, "더 깊은 설명")])
    code, out = check(prs)
    assert code == 1 and "4단계" in out


def test_reports_typed_bullet(check):
    prs = new_deck()
    add_body(prs, items=[(1, "• 직접 입력한 기호")])
    code, out = check(prs)
    assert code == 1 and "글자로 입력" in out


def test_lists_missing_bullet_without_failing(check):
    prs = new_deck()
    s = add_body(prs)
    etree.SubElement(s.placeholders[1].text_frame.paragraphs[1]._p.get_or_add_pPr(), f"{{{A}}}buNone")
    code, out = check(prs)
    assert code == 0 and "확인 2쪽 [글머리기호]" in out


def test_numbered_steps_are_accepted(check):
    prs = new_deck()
    s = add_body(prs)
    ppr = s.placeholders[1].text_frame.paragraphs[1]._p.get_or_add_pPr()
    etree.SubElement(ppr, f"{{{A}}}buAutoNum").set("type", "arabicPeriod")
    code, out = check(prs)
    assert code == 0 and "[글머리기호]" not in out


def test_reference_page_uses_plain_list(check):
    prs = new_deck()
    s = add_body(prs, title="참고문헌", topic='[1] W. Diffie, "New Directions in Cryptography," 1976', items=[])
    p = s.placeholders[1].text_frame.paragraphs[0]
    p.runs[0].font.size = Pt(14)
    etree.SubElement(p._p.get_or_add_pPr(), f"{{{A}}}buNone")
    code, out = check(prs)
    assert code == 0 and "[글머리기호]" not in out, out


def test_reports_bullet_on_reference_page(check):
    prs = new_deck()
    s = add_body(prs, title="참고문헌", topic='[1] W. Diffie, "New Directions in Cryptography," 1976', items=[])
    s.placeholders[1].text_frame.paragraphs[0].runs[0].font.size = Pt(14)
    code, out = check(prs)
    assert code == 1 and "[글머리기호]" in out


# ---------- 약어 ----------

def test_reports_abbreviation_defined_twice(check):
    prs = new_deck()
    add_body(prs, items=[(1, "KDC 사용")], abbr="KDC: Key Distribution Center")
    add_body(prs, title="2. 한계", topic="신뢰 문제", items=[(1, "KDC 침해")], abbr="KDC: Key Distribution Center")
    code, out = check(prs)
    assert code == 1 and "3쪽 [약어]" in out and "KDC" in out


def test_reports_abbreviation_defined_after_first_use(check):
    prs = new_deck()
    add_body(prs, items=[(1, "KDC 사용")])
    add_body(prs, title="2. 한계", topic="신뢰 문제", items=[(1, "KDC 침해")], abbr="KDC: Key Distribution Center")
    code, out = check(prs)
    assert code == 1 and "2쪽" in out and "KDC" in out


def test_lists_undefined_abbreviation_without_failing(check):
    prs = new_deck()
    add_body(prs, items=[(1, "TLS 적용")])
    code, out = check(prs)
    assert code == 0 and "확인 2쪽 [약어]" in out and "TLS" in out


def test_lists_undefined_mixed_case_abbreviation(check):
    prs = new_deck()
    add_body(prs, items=[(1, "IoT 기기 인증")])
    assert "IoT" in check(prs)[1]


def test_reads_definitions_separated_by_line_break(check):
    prs = new_deck()
    add_body(prs, items=[(1, "KDC와 TLS 사용")], abbr="KDC: Key Distribution Center\vTLS: Transport Layer Security")
    code, out = check(prs)
    assert code == 0 and "[약어]" not in out, out


def test_reads_definitions_below_title_row(check):
    prs = new_deck()
    s = add_body(prs, items=[(1, "KDC 사용")])
    add_text(s, "KDC: Key Distribution Center", 9, left=6, top=1.2, width=3.8)
    code, out = check(prs)
    assert code == 0 and "[약어]" not in out, out


@pytest.mark.parametrize("note,item", [
    ("KDC: Key Distribution Center\nC: 암호문", "KDC로 C 전달"),
    ('[1] W. Diffie, "New Directions in Cryptography," IEEE TIT, 1976', "공개키 개념 제안 [1]"),
])
def test_reads_notes_continued_below_title_row(check, note, item):
    prs = new_deck()
    s = add_body(prs, items=[(1, item)])
    add_text(s, note, 9, left=6, top=1.2, width=3.8)
    code, out = check(prs)
    assert code == 0 and "[약어]" not in out, out


def test_reads_definition_with_parentheses_in_middle(check):
    prs = new_deck()
    add_body(prs, items=[(1, "ECC 사용")])
    add_body(prs, title="2. 적용", topic="적용 방식", items=[(1, "ECC 적용")],
             abbr="ECC: Elliptic Curve (Public-Key) Cryptography")
    out = check(prs)[1]
    assert "ECC: 처음 나온 쪽은 여기인데 3쪽에 적음" in out, out


@pytest.mark.parametrize("text", ["TTL: 64", "SYN: 1\nACK: 0"])
def test_value_label_is_not_definition(check, text):
    prs = new_deck()
    add_text(add_body(prs), text, 12, left=1, top=4, width=2)
    assert "[글자 크기]" not in check(prs)[1]


@pytest.mark.parametrize("text,size", [("Alice: 난수 생성", 14), ("[TLS 1.3: 핸드셰이크]", 10), ("TLS: 전송 계층 보안", 20)])
def test_text_below_title_row_that_is_not_note(check, text, size):
    """제목 줄 아래 오른쪽은 전체 구조도 자리이기도 함. 약어 자리는 9pt라 글자 크기로 구분"""
    prs = new_deck()
    add_text(add_body(prs), text, size, left=6, top=1.2, width=3.8)
    assert "약어 " not in check(prs)[1]


def test_reads_note_size_set_on_paragraph(check):
    prs = new_deck()
    s = add_body(prs, items=[(1, "KDC로 C 전달")])
    box = add_text(s, "KDC: Key Distribution Center\nC: 암호문", 9, left=6, top=1.2, width=3.8)
    for p in box.text_frame.paragraphs:
        p.runs[0].font.size, p.font.size = None, Pt(9)
    code, out = check(prs)
    assert code == 0 and "[약어]" not in out, out


def test_note_size_follows_size_option(check):
    prs = new_deck()
    s = add_body(prs, items=[(1, "KDC로 C 전달")])
    add_text(s, "KDC: Key Distribution Center\nC: 암호문", 10, left=6, top=1.2, width=3.8)
    add_text(s, "[Step 1: 키 교환]", 12, left=6, top=1.8, width=3.8)
    code, out = check(prs, "--size", "약어=10", "--size", "캡션=12")
    assert code == 0 and "[약어]" not in out, out


def test_caption_rounded_on_scaled_page_is_not_note(check):
    prs = new_deck()
    prs.slide_height = Inches(8)
    add_text(add_body(prs), "[TLS 1.3: 핸드셰이크]", 10.6, left=6, top=1.2, width=3.8)
    assert "약어 " not in check(prs)[1]


def test_value_label_anywhere_is_not_note(check):
    prs = new_deck()
    add_text(add_body(prs), "CA: Root", 12, left=1, top=4, width=2)
    assert "약어 " not in check(prs)[1]


def test_reference_without_space_is_not_definition(check):
    prs = new_deck()
    for title, topic in (("1. 키 관리", "키 관리 권고 [1]"), ("2. 키 길이", "키 길이 권고 [1]")):
        add_body(prs, title=title, topic=topic, abbr="[1]NIST: Special Publication 800-57, 2020")
    assert "이미 적음" not in check(prs)[1]


def test_reference_after_line_break_does_not_define_abbreviation(check):
    prs = new_deck()
    add_body(prs, items=[(1, "RSA 서명 [1]")],
             abbr='C: 암호문\v[1] R. Rivest, "RSA: A Method for Obtaining Digital Signatures," CACM, 1978')
    assert "뜻이 적히지 않음: RSA" in check(prs)[1]


@pytest.mark.parametrize("size,args", [(10, ("--size", "약어=10")), (9, ())])
def test_caption_with_colon_below_title_row_is_not_note(check, tmp_path, size, args):
    prs = new_deck()
    s = add_body(prs)
    add_picture(s, tmp_path, top=3)
    add_text(s, "[Step 1: 키 교환]", size, left=6, top=1.2, width=3.8)
    out = check(prs, *args)[1]
    assert "그림·표 1개에 캡션 없음" not in out and ("캡션 9pt" in out) == (size == 9), out


def test_reads_note_size_from_presentation_default(check):
    prs = new_deck()
    prs.part._element.find(f"{{{P}}}defaultTextStyle/{{{A}}}lvl1pPr/{{{A}}}defRPr").set("sz", "900")
    s = add_body(prs, items=[(1, "KDC로 C 전달")])
    box = add_text(s, "KDC: Key Distribution Center\nC: 암호문", 9, left=6, top=1.2, width=3.8)
    for p in box.text_frame.paragraphs:
        p.runs[0].font.size = None
    assert "[약어]" not in check(prs)[1]


def test_reference_title_with_colon_does_not_define_abbreviation(check):
    prs = new_deck()
    add_body(prs, items=[(1, "RSA 서명 [1]")],
             abbr='[1] R. Rivest, "RSA: A Method for Obtaining Digital Signatures," CACM, 1978')
    assert "뜻이 적히지 않음: RSA" in check(prs)[1]


def test_reads_symbols_after_line_break(check):
    prs = new_deck()
    add_body(prs, items=[(1, "KA와 KB 계산")], abbr="C: 암호문\vKA, KB: 공유 비밀")
    assert "[약어]" not in check(prs)[1]


def test_reference_page_is_not_first_use(check):
    prs = new_deck()
    add_body(prs)
    s = add_body(prs, title="참고문헌", topic='[1] E. Barker, "Key Management," NIST SP 800-57, 2020', items=[])
    s.placeholders[1].text_frame.paragraphs[0].runs[0].font.size = Pt(14)
    add_body(prs, title="부록 A. 키 관리", topic="NIST 권고", items=[],
             abbr="NIST: National Institute of Standards and Technology")
    assert "처음 나온 쪽" not in check(prs)[1]


def test_symbol_with_korean_meaning_is_not_an_abbreviation(check):
    prs = new_deck()
    add_body(prs, items=[(1, "DB로 복호화")], abbr="DB: Bob의 deciphering key")
    add_body(prs, title="2. 서명", topic="서명 방식", items=[(1, "DB로 서명")], abbr="DB: Bob의 deciphering key")
    code, out = check(prs)
    assert code == 0, out


def test_definition_may_have_korean_note_in_parentheses(check):
    prs = new_deck()
    add_body(prs, items=[(1, "RSA 사용")], abbr="RSA: Rivest–Shamir–Adleman(개발자 3인의 성)")
    assert "RSA" not in check(prs)[1]


def test_symbol_explained_on_page_is_not_undefined(check):
    prs = new_deck()
    add_body(prs, items=[(1, "KA와 KB 계산")], abbr="KA, KB: Mallory가 각각 공유하는 비밀")
    assert "[약어]" not in check(prs)[1]


def test_ignores_abbreviations_in_reference_list(check):
    prs = new_deck()
    s = add_body(prs, title="참고문헌", topic='[1] E. Barker, "Key Management," NIST SP 800-57, 2020', items=[])
    s.placeholders[1].text_frame.paragraphs[0].runs[0].font.size = Pt(14)
    assert "[약어]" not in check(prs)[1]


def test_ignores_roman_numerals_and_uppercase_words(check):
    prs = new_deck()
    add_body(prs, title="II. INTRODUCTION")
    assert "[약어]" not in check(prs)[1]


# ---------- 캡션 ----------

def test_reports_picture_without_caption(check, tmp_path):
    prs = new_deck()
    add_picture(add_body(prs), tmp_path)
    code, out = check(prs)
    assert code == 1 and "2쪽 [캡션]" in out


def test_accepts_caption_starting_with_number(check, tmp_path):
    prs = new_deck()
    s = add_body(prs)
    add_picture(s, tmp_path)
    add_text(s, "[2025년 침해 사고 현황]", 10, top=5.1)
    code, out = check(prs)
    assert code == 0 and "[캡션]" not in out, out


def test_accepts_caption_in_placeholder(check, tmp_path):
    prs = new_deck()
    s = prs.slides.add_slide(prs.slide_layouts[3])  # 본문 개체 틀이 둘인 레이아웃
    s.shapes.title.text = "1. 키 분배"
    s.placeholders[1].text_frame.text = "키 분배 방식"
    s.placeholders[1].text_frame.paragraphs[0].runs[0].font.size = Pt(20)
    s.placeholders[2].text_frame.text = "[키 분배 시나리오]"
    s.placeholders[2].text_frame.paragraphs[0].runs[0].font.size = Pt(10)
    add_picture(s, tmp_path)
    code, out = check(prs)
    assert code == 0, out


def test_ignores_small_icon_without_caption(check, tmp_path):
    prs = new_deck()
    add_picture(add_body(prs), tmp_path, size=(0.5, 0.5))
    assert check(prs)[0] == 0


def test_ignores_full_page_background_picture(check, tmp_path):
    prs = new_deck()
    add_picture(add_body(prs), tmp_path, size=(10, 7.5), top=0)
    code, out = check(prs)
    assert code == 0 and "[캡션]" not in out


def test_lists_page_with_fewer_captions_than_pictures(check, tmp_path):
    prs = new_deck()
    s = add_body(prs)
    add_picture(s, tmp_path, size=(3, 1.5), top=2)
    add_picture(s, tmp_path, size=(3, 1.5), top=4)
    add_text(s, "[키 분배 시나리오]", 10, top=5.6)
    code, out = check(prs)
    assert code == 0 and "확인 2쪽 [캡션]" in out


def test_lists_drawn_figure_without_caption(check):
    prs = new_deck()
    s = add_body(prs)
    for i in range(3):
        s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(1 + 2 * i), Inches(4), Inches(1), Inches(0.5)).shadow.inherit = False
        line = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(2 + 2 * i), Inches(4), Inches(3 + 2 * i), Inches(4))
        etree.SubElement(line._element.spPr, f"{{{A}}}effectLst")  # 연결선도 테마 그림자를 물려받음
    code, out = check(prs)
    assert code == 0 and "확인 2쪽 [캡션]" in out


# ---------- (계속) ----------

@pytest.mark.parametrize("second", ["1. 키 분배", "1. 키 분배 (계속)"])
def test_reports_continued_title(check, second):
    prs = new_deck()
    add_body(prs)
    add_body(prs, title=second, topic="다른 주제")
    code, out = check(prs)
    assert code == 1 and "3쪽 [계속]" in out


def test_reports_continued_topic(check):
    prs = new_deck()
    add_body(prs)
    add_body(prs, title="1. 키 분배(계속)", topic="키 분배 방식")
    code, out = check(prs)
    assert code == 1 and "3쪽 [계속]" in out


def test_reports_continued_mark_on_new_title(check):
    prs = new_deck()
    add_body(prs)
    add_body(prs, title="2. 한계(계속)", topic="신뢰 문제")
    code, out = check(prs)
    assert code == 1 and "3쪽 [계속]" in out


def test_reports_continued_mark_on_first_body_page(check):
    prs = new_deck()
    add_body(prs, title="1. 키 분배(계속)")
    code, out = check(prs)
    assert code == 1 and "2쪽 [계속]" in out


def test_skipped_page_ends_continuation(check):
    prs = new_deck()
    add_body(prs, title="결론", topic="요약")
    add_text(prs.slides.add_slide(prs.slide_layouts[6]), "경청해 주셔서 감사합니다.", 40, top=3)
    add_body(prs, title="결론", topic="추가 자료")
    assert "[계속]" not in check(prs)[1]


def test_appendix_pages_may_share_title(check):
    prs = new_deck()
    add_body(prs, title="부록", topic="발급 과정")
    add_body(prs, title="부록", topic="폐기 과정")
    assert check(prs)[0] == 0


# ---------- 디자인 ----------

def test_reports_rounded_box(check):
    prs = new_deck()
    s = add_body(prs)
    s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(1), Inches(4), Inches(2), Inches(1))
    code, out = check(prs)
    assert code == 1 and "2쪽 [디자인]" in out and "둥근" in out


def add_box(slide, fill=None, text=""):
    """효과가 없는 직각 상자"""
    box = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(1), Inches(4), Inches(2), Inches(1))
    box.shadow.inherit = False
    box.text_frame.text = text
    if fill:
        box.fill.solid()
        box.fill.fore_color.rgb = RGBColor.from_string(fill)
    else:
        box.fill.background()
    return box


def test_accepts_plain_box(check):
    prs = new_deck()
    add_box(add_body(prs), text="인증 서버")
    code, out = check(prs)
    assert code == 0 and "[디자인]" not in out


def test_ignores_template_design_on_cover(check):
    prs = new_deck()
    prs.slides[0].shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, 0, 0, Inches(2), Inches(1))
    assert check(prs)[0] == 0


@pytest.mark.parametrize("effect", ["outerShdw", "glow"])
def test_reports_effect(check, effect):
    prs = new_deck()
    box = add_box(add_body(prs))
    etree.SubElement(box._element.spPr.find(f"{{{A}}}effectLst"), f"{{{A}}}{effect}")
    code, out = check(prs)
    assert code == 1 and "2쪽 [디자인]" in out


def test_reports_shadow_inherited_from_theme(check):
    prs = new_deck()
    add_box(add_body(prs)).shadow.inherit = True  # 도형의 기본 스타일이 테마 그림자를 가리킴
    code, out = check(prs)
    assert code == 1 and "2쪽 [디자인]" in out and "그림자" in out


def test_reports_gradient(check):
    prs = new_deck()
    add_box(add_body(prs)).fill.gradient()
    code, out = check(prs)
    assert code == 1 and "그라데이션" in out


def test_lists_pale_fill_without_failing(check):
    prs = new_deck()
    add_box(add_body(prs), fill="E8F1FB", text="핵심 요약")
    code, out = check(prs)
    assert code == 0 and "확인 2쪽 [디자인]" in out and "E8F1FB" in out


@pytest.mark.parametrize("emoji", ["🔒", "⏰", "❤️"])
def test_reports_emoji(check, emoji):
    prs = new_deck()
    add_body(prs, items=[(1, f"{emoji} 안전한 채널")])
    code, out = check(prs)
    assert code == 1 and "이모지" in out


# ---------- 문체 ----------

@pytest.mark.parametrize("text", ["키를 안전하게 분배한다.", "키 분배가 필요합니다", "안전해요", "효과가 커요",
                                  "키가 유출됐다", "공격이 가능하다"])
def test_reports_sentence_ending(check, text):
    prs = new_deck()
    add_body(prs, items=[(1, text)])
    code, out = check(prs)
    assert code == 1 and "2쪽 [문체]" in out


@pytest.mark.parametrize("text", ["안전한 채널 필요", "세션마다", "사용자 인증 수행함", "프로토콜 개요", "저장 공간 수요"])
def test_accepts_noun_ending(check, text):
    prs = new_deck()
    add_body(prs, items=[(1, text)])
    assert check(prs)[0] == 0


def test_lists_ambiguous_ending_without_failing(check):
    prs = new_deck()
    add_body(prs, items=[(1, "인증 요청 과다")])
    code, out = check(prs)
    assert code == 0 and "확인 2쪽 [문체]" in out


def test_translation_option_allows_sentences(check):
    prs = new_deck()
    add_body(prs, items=[(1, "본 논문은 새로운 방식을 제안한다.")])
    assert check(prs, "--translation", "2")[0] == 0


def test_checks_body_page_that_mentions_qna(check):
    prs = new_deck()
    s = add_body(prs, items=[(1, "Q&A"), (1, "게시판 항목"), (1, "질의 항목"), (1, "응답 항목")])
    s.placeholders[1].text_frame.paragraphs[2].runs[0].font.size = Pt(28)
    assert check(prs)[0] == 1


def test_skips_contents_and_closing_pages(check):
    prs = new_deck()
    add_body(prs, title="목차", topic="1. 키 분배")
    s = add_body(prs)
    s.placeholders[1].text_frame.text = "키 분배 방식"
    add_text(prs.slides.add_slide(prs.slide_layouts[6]), "경청해 주셔서 감사합니다.", 40, top=3)
    code, out = check(prs)
    assert code == 0, out


def test_skips_closing_page_with_footers(check):
    prs = new_deck()
    add_body(prs)
    layout = prs.slide_layouts[6]
    s = prs.slides.add_slide(layout)
    footers = {PP_PLACEHOLDER.FOOTER: "키 분배", PP_PLACEHOLDER.SLIDE_NUMBER: "3"}
    for ph in layout.placeholders:
        if ph.placeholder_format.type in footers:
            s.shapes._spTree.append(copy.deepcopy(ph._element))
    for ph in s.placeholders:
        ph.text_frame.text = footers[ph.placeholder_format.type]
    add_text(s, "경청해 주셔서 감사합니다.", 40, top=3)
    add_text(s, "Q&A", 28, top=4.5)
    code, out = check(prs)
    assert code == 0, out


# ---------- 입력 오류 ----------

def test_rejects_reversed_translation_range(tmp_path):
    path = tmp_path / "deck.pptx"
    new_deck().save(path)
    r = subprocess.run([sys.executable, str(SCRIPT), str(path), "--translation", "3-2"], capture_output=True, text=True)
    assert r.returncode == 2 and "Traceback" not in r.stderr


def test_unreadable_file_exits_2(tmp_path):
    path = tmp_path / "broken.pptx"
    path.write_text("not a pptx")
    r = subprocess.run([sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True)
    assert r.returncode == 2 and "Traceback" not in r.stderr and "broken.pptx" in r.stderr
