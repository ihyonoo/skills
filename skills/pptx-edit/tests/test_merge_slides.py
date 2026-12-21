import io
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from PIL import Image
from pptx import Presentation
from pptx.util import Inches

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "merge_slides.py"
TITLE_ONLY = 5  # python-pptx 기본 서식의 "Title Only" 레이아웃


# ---------- 시험용 덱 도구 ----------

def make_deck(path, n=4, notes=None):
    prs = Presentation()
    for i in range(n):
        s = prs.slides.add_slide(prs.slide_layouts[TITLE_ONLY])
        s.shapes.title.text = f"s{i + 1}"
        if notes and i + 1 in notes:
            s.notes_slide.notes_text_frame.text = notes[i + 1]
    prs.save(path)


def edit(src, dst, fn):
    prs = Presentation(src)
    fn(prs)
    prs.save(dst)


def set_title(page, text):
    return lambda prs: setattr(prs.slides[page - 1].shapes.title, "text", text)


def delete_slide(page):
    def fn(prs):
        lst = prs.slides._sldIdLst
        sld = lst[page - 1]
        prs.part.drop_rel(sld.rId)
        lst.remove(sld)
    return fn


def add_slide(after_page, text):
    def fn(prs):
        s = prs.slides.add_slide(prs.slide_layouts[TITLE_ONLY])
        s.shapes.title.text = text
        lst = prs.slides._sldIdLst
        new = lst[-1]
        lst.remove(new)
        lst.insert(after_page, new)
    return fn


def titles(path):
    return [s.shapes.title.text for s in Presentation(path).slides]


def slide_ids(path):
    return [s.slide_id for s in Presentation(path).slides]


def png_bytes(color):
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), color).save(buf, "PNG")
    return buf.getvalue()


def run(base, work, current, *args):
    return subprocess.run([sys.executable, str(SCRIPT), str(base), str(work), str(current), *map(str, args)],
                          capture_output=True, text=True)


@pytest.fixture
def decks(tmp_path):
    base = tmp_path / "base.pptx"
    make_deck(base)
    return base, tmp_path / "work.pptx", tmp_path / "deck.pptx", tmp_path / "out.pptx"


# ---------- 병합 ----------

def test_merges_changed_slide_and_keeps_user_edits(decks):
    base, work, cur, out = decks
    edit(base, work, set_title(2, "mine"))
    edit(base, cur, set_title(4, "user"))
    r = run(base, work, cur, "-o", out)
    assert r.returncode == 0, r.stderr
    assert titles(out) == ["s1", "mine", "s3", "user"]


def test_writes_in_place_by_default(decks):
    base, work, cur, _ = decks
    edit(base, work, set_title(2, "mine"))
    edit(base, cur, set_title(4, "user"))
    r = run(base, work, cur)
    assert r.returncode == 0, r.stderr
    assert titles(cur) == ["s1", "mine", "s3", "user"]


def test_keeps_file_permission_when_writing_in_place(decks):
    base, work, cur, _ = decks
    edit(base, work, set_title(2, "mine"))
    edit(base, cur, set_title(4, "user"))
    cur.chmod(0o644)
    r = run(base, work, cur)
    assert r.returncode == 0, r.stderr
    assert oct(cur.stat().st_mode & 0o777) == oct(0o644)


def test_matches_slides_by_id_after_part_renumbering(decks):
    base, work, cur, out = decks
    edit(base, work, set_title(3, "mine"))
    edit(base, cur, delete_slide(1))
    # 저장 시 파일 번호가 다시 매겨져 base의 3쪽 파일과 이름이 달라야 시험이 성립한다
    assert Presentation(cur).slides[1].part.partname != Presentation(base).slides[2].part.partname
    r = run(base, work, cur, "-o", out)
    assert r.returncode == 0, r.stderr
    assert titles(out) == ["s2", "mine", "s4"]


def test_copies_new_picture_into_current(decks):
    base, work, cur, out = decks
    img = png_bytes((200, 30, 30))
    edit(base, work, lambda prs: prs.slides[1].shapes.add_picture(io.BytesIO(img), Inches(1), Inches(1)))
    edit(base, cur, set_title(4, "user"))
    r = run(base, work, cur, "-o", out)
    assert r.returncode == 0, r.stderr
    pics = [sh for sh in Presentation(out).slides[1].shapes if sh.shape_type == 13]
    assert [p.image.blob for p in pics] == [img]
    assert titles(out)[3] == "user"


def test_keeps_notes_of_replaced_slide(tmp_path):
    base, work, cur, out = (tmp_path / n for n in ("base.pptx", "work.pptx", "deck.pptx", "out.pptx"))
    make_deck(base, notes={2: "note two"})
    edit(base, work, set_title(2, "mine"))
    edit(base, cur, set_title(4, "user"))
    r = run(base, work, cur, "-o", out)
    assert r.returncode == 0, r.stderr
    s2 = Presentation(out).slides[1]
    assert s2.shapes.title.text == "mine"
    assert s2.notes_slide.notes_text_frame.text == "note two"


def test_inserts_added_slide_after_predecessor_with_unique_id(decks):
    base, work, cur, out = decks
    edit(base, work, add_slide(2, "new"))
    edit(base, cur, add_slide(4, "user-new"))
    r = run(base, work, cur, "-o", out)
    assert r.returncode == 0, r.stderr
    assert titles(out) == ["s1", "s2", "new", "s3", "s4", "user-new"]
    ids = slide_ids(out)
    assert len(ids) == len(set(ids))
    assert Presentation(out).slides[2].slide_layout.name == "Title Only"


def test_removes_slide_deleted_in_work(decks):
    base, work, cur, out = decks
    edit(base, work, delete_slide(3))
    edit(base, cur, set_title(4, "user"))
    r = run(base, work, cur, "-o", out)
    assert r.returncode == 0, r.stderr
    assert titles(out) == ["s1", "s2", "user"]


def test_output_is_valid_zip_with_content_types_first(decks):
    base, work, cur, out = decks
    img = png_bytes((10, 10, 200))
    edit(base, work, lambda prs: prs.slides[0].shapes.add_picture(io.BytesIO(img), Inches(1), Inches(1)))
    edit(base, cur, set_title(4, "user"))
    assert run(base, work, cur, "-o", out).returncode == 0
    with zipfile.ZipFile(out) as z:
        assert z.namelist()[0] == "[Content_Types].xml"
        assert z.testzip() is None


def media_parts(path):
    with zipfile.ZipFile(path) as z:
        return {n: z.read(n) for n in z.namelist() if n.startswith("ppt/media/")}


def referenced_parts(path):
    import posixpath
    from lxml import etree
    out = set()
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if not n.endswith(".rels"):
                continue
            src_dir = posixpath.dirname(posixpath.dirname(n))
            for r in etree.fromstring(z.read(n)):
                if r.get("TargetMode") != "External":
                    out.add(posixpath.normpath(posixpath.join(src_dir, r.get("Target"))))
    return out


def test_leaves_no_unreferenced_media(tmp_path):
    base, work, cur, out = (tmp_path / n for n in ("base.pptx", "work.pptx", "deck.pptx", "out.pptx"))
    make_deck(base)
    edit(base, base, lambda prs: prs.slides[1].shapes.add_picture(io.BytesIO(png_bytes((1, 2, 3))), Inches(1), Inches(1)))

    def replace_picture(prs):
        pic = [sh for sh in prs.slides[1].shapes if sh.shape_type == 13][0]
        pic._element.getparent().remove(pic._element)
        prs.slides[1].shapes.add_picture(io.BytesIO(png_bytes((9, 9, 9))), Inches(1), Inches(1))
    edit(base, work, replace_picture)
    edit(base, cur, set_title(4, "user"))
    assert run(base, work, cur, "-o", out).returncode == 0
    assert set(media_parts(out)) <= referenced_parts(out)


def test_does_not_duplicate_media_already_in_current(tmp_path):
    base, work, cur, out = (tmp_path / n for n in ("base.pptx", "work.pptx", "deck.pptx", "out.pptx"))
    make_deck(base)
    img = png_bytes((5, 6, 7))
    edit(base, base, lambda prs: prs.slides[1].shapes.add_picture(io.BytesIO(img), Inches(1), Inches(1)))
    edit(base, work, set_title(2, "mine"))
    edit(base, cur, set_title(4, "user"))
    assert run(base, work, cur, "-o", out).returncode == 0
    assert list(media_parts(out).values()).count(img) == 1


P14 = "http://schemas.microsoft.com/office/powerpoint/2010/main"
SECTION_EXT = "{521415D9-36F7-43E2-AB2F-B90AF26B5E84}"


def add_sections(groups):
    # groups: [(이름, [쪽 번호...]), ...]
    def fn(prs):
        from lxml import etree
        pres = prs.part._element
        ids = [s.slide_id for s in prs.slides]
        P = "http://schemas.openxmlformats.org/presentationml/2006/main"
        ext_lst = pres.find(f"{{{P}}}extLst")
        if ext_lst is None:
            ext_lst = etree.SubElement(pres, f"{{{P}}}extLst")
        ext = etree.SubElement(ext_lst, f"{{{P}}}ext", uri=SECTION_EXT)
        lst = etree.SubElement(ext, f"{{{P14}}}sectionLst")
        for i, (name, pages) in enumerate(groups):
            sec = etree.SubElement(lst, f"{{{P14}}}section", name=name, id=f"{{00000000-0000-0000-0000-00000000000{i}}}")
            sl = etree.SubElement(sec, f"{{{P14}}}sldIdLst")
            for p in pages:
                etree.SubElement(sl, f"{{{P14}}}sldId", id=str(ids[p - 1]))
    return fn


def sections(path):
    prs = Presentation(path)
    pos = {s.slide_id: s.shapes.title.text for s in prs.slides}
    secs = prs.part._element.findall(f".//{{{P14}}}section")
    return [(s.get("name"), [pos[int(i.get("id"))] for i in s.findall(f".//{{{P14}}}sldId")]) for s in secs]


def test_updates_sections_for_added_and_removed_slides(decks):
    base, work, cur, out = decks
    edit(base, base, add_sections([("A", [1, 2]), ("B", [3, 4])]))

    def work_fn(prs):
        add_slide(3, "new")(prs)
        delete_slide(1)(prs)
    edit(base, work, work_fn)
    edit(base, cur, set_title(4, "user"))
    r = run(base, work, cur, "-o", out)
    assert r.returncode == 0, r.stderr
    assert sections(out) == [("A", ["s2"]), ("B", ["s3", "new", "user"])]


# ---------- 충돌과 거부 ----------

def test_conflict_when_both_edit_same_slide_writes_nothing(decks):
    base, work, cur, out = decks
    edit(base, work, set_title(2, "mine"))
    edit(base, cur, set_title(2, "user"))
    r = run(base, work, cur, "-o", out)
    assert r.returncode != 0
    assert "충돌" in r.stderr and "2쪽" in r.stderr
    assert not out.exists()


def test_overwrite_option_resolves_conflict(decks):
    base, work, cur, out = decks
    edit(base, work, set_title(2, "mine"))
    edit(base, cur, set_title(2, "user"))
    r = run(base, work, cur, "-o", out, "--overwrite", 2)
    assert r.returncode == 0, r.stderr
    assert titles(out)[1] == "mine"


def test_conflict_when_user_deleted_edited_slide(decks):
    base, work, cur, out = decks
    edit(base, work, set_title(2, "mine"))
    edit(base, cur, delete_slide(2))
    r = run(base, work, cur, "-o", out)
    assert r.returncode != 0
    assert "충돌" in r.stderr
    assert not out.exists()


def test_rejects_reordered_slides(decks):
    base, work, cur, out = decks

    def swap(prs):
        lst = prs.slides._sldIdLst
        first = lst[0]
        lst.remove(first)
        lst.insert(1, first)
    edit(base, work, swap)
    edit(base, cur, set_title(4, "user"))
    r = run(base, work, cur, "-o", out)
    assert r.returncode != 0
    assert "순서" in r.stderr
    assert not out.exists()


def test_refuses_while_powerpoint_lock_file_exists(decks):
    base, work, cur, _ = decks
    edit(base, work, set_title(2, "mine"))
    edit(base, cur, set_title(4, "user"))
    lock = cur.parent / ("~$" + cur.name)
    lock.write_bytes(b"")
    r = run(base, work, cur)
    assert r.returncode != 0
    assert "열려" in r.stderr
    assert titles(cur) == ["s1", "s2", "s3", "user"]
