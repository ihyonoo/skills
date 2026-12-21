import subprocess
import sys
from pathlib import Path

import pytest
from lxml import etree
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "add_steps.py"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"


@pytest.fixture
def deck(tmp_path):
    """2쪽에 화살표1, 설명1, 화살표2가 있는 덱"""
    prs = Presentation()
    for _ in range(2):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
    for i, name in enumerate(["화살표1", "설명1", "화살표2"]):
        slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(i), 0, Inches(1), Inches(1)).name = name
    path = tmp_path / "deck.pptx"
    prs.save(path)
    return path


def run(*args):
    r = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True)
    assert "Traceback" not in r.stderr, r.stderr
    return r


def clicks(path, page=2):
    """클릭마다 나타나는 도형 이름 목록"""
    slide = Presentation(path).slides[page - 1]
    names = {str(s.shape_id): s.name for s in slide.shapes}
    timing = slide._element.find(f"{P}timing")
    if timing is None:
        return None
    result = []
    for effect in timing.iter(f"{P}cTn"):
        if effect.get("presetClass") != "entr":
            continue
        if effect.get("nodeType") == "clickEffect":
            result.append([])
        result[-1].append(names[effect.find(f".//{P}spTgt").get("spid")])
    return result


def test_each_step_appears_on_its_own_click(deck):
    assert run(deck, 2, "화살표1,설명1", "화살표2").returncode == 0
    assert clicks(deck) == [["화살표1", "설명1"], ["화살표2"]]


def test_finds_shape_that_contains_equation(deck):
    """PowerPoint는 수식이 든 도형을 mc:AlternateContent로 감싸고, 대체 도형에 같은 이름을 쓴다"""
    mc = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
    prs = Presentation(deck)
    shape = prs.slides[1].shapes[1]
    shape_id, element = str(shape.shape_id), shape._element
    outer = etree.Element(f"{mc}AlternateContent")
    element.addprevious(outer)
    etree.SubElement(outer, f"{mc}Fallback").append(etree.fromstring(etree.tostring(element)))
    choice = etree.Element(f"{mc}Choice", Requires="a14",
                           nsmap={"a14": "http://schemas.microsoft.com/office/drawing/2010/main"})
    outer.insert(0, choice)
    choice.append(element)
    prs.save(deck)
    r = run(deck, 2, "설명1")
    assert r.returncode == 0, r.stderr
    targets = [n.get("spid") for n in Presentation(deck).slides[1]._element.iter(f"{P}spTgt")]
    assert targets == [shape_id]


def test_reads_only_first_choice(deck):
    """mc:AlternateContent에 Choice가 둘 이상이면 PowerPoint처럼 첫 번째만 본다"""
    mc = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
    prs = Presentation(deck)
    element = prs.slides[1].shapes[1]._element
    outer = etree.Element(f"{mc}AlternateContent")
    element.addprevious(outer)
    for requires in ("a14", "p14"):
        choice = etree.SubElement(outer, f"{mc}Choice", Requires=requires)
        choice.append(etree.fromstring(etree.tostring(element)))
    first_id = element.find(f"*/{P}cNvPr").get("id")
    choice.find(f"*/*/{P}cNvPr").set("id", "99")
    element.getparent().remove(element)
    prs.save(deck)
    r = run(deck, 2, "설명1")
    assert r.returncode == 0, r.stderr
    assert [n.get("spid") for n in Presentation(deck).slides[1]._element.iter(f"{P}spTgt")] == [first_id]


def test_time_node_ids_are_unique(deck):
    run(deck, 2, "화살표1,설명1", "화살표2")
    ids = [n.get("id") for n in Presentation(deck).slides[1]._element.iter(f"{P}cTn")]
    assert ids and len(ids) == len(set(ids))


def test_other_pages_are_unchanged(deck):
    assert run(deck, 2, "화살표1").returncode == 0
    assert clicks(deck, page=1) is None


@pytest.mark.parametrize("steps,message", [
    (["없는 도형"], "없는 도형"),
    (["화살표1", "화살표1"], "화살표1"),
])
def test_rejects_bad_names_without_writing(deck, steps, message):
    before = deck.read_bytes()
    r = run(deck, 2, *steps)
    assert r.returncode == 2 and message in r.stderr and deck.read_bytes() == before


def test_rejects_ambiguous_shape_name(deck):
    prs = Presentation(deck)
    prs.slides[1].shapes[1].name = "화살표1"
    prs.save(deck)
    r = run(deck, 2, "화살표1")
    assert r.returncode == 2 and "둘 이상" in r.stderr


def test_rejects_page_that_already_has_animation(deck):
    run(deck, 2, "화살표1")
    r = run(deck, 2, "화살표2")
    assert r.returncode == 2 and "이미" in r.stderr and clicks(deck) == [["화살표1"]]


def test_rejects_missing_page(deck):
    r = run(deck, 9, "화살표1")
    assert r.returncode == 2 and "없는 쪽: 9" in r.stderr
