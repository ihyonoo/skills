#!/usr/bin/env python3
"""작업본(WORK)에서 바뀐 슬라이드만 사용자의 최신 파일(CURRENT)에 병합한다.

BASE    작업 시작 시점에 복사해 둔 원본
WORK    BASE를 복사해 고친 작업본
CURRENT 사용자가 그동안 편집하고 저장한 최신 파일 (기본 출력 위치)

슬라이드는 presentation.xml의 sldId 값으로 대응시킨다.
"""
import argparse
import hashlib
import os
import posixpath
import sys
import shutil
import tempfile
import zipfile

from lxml import etree

P = "http://schemas.openxmlformats.org/presentationml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PR = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
P14 = "http://schemas.microsoft.com/office/powerpoint/2010/main"
REL_BASE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
BINARY_RELS = {"image", "media", "video", "audio", "hdphoto"}


class MergeError(Exception):
    pass


def rels_path(part):
    d, n = posixpath.split(part)
    return posixpath.join(d, "_rels", n + ".rels")


def rel_kind(rel):
    return rel["Type"].rsplit("/", 1)[-1]


class Deck:
    def __init__(self, path):
        with zipfile.ZipFile(path) as z:
            self.names = z.namelist()
            self.parts = {n: z.read(n) for n in self.names}
        self.pres = etree.fromstring(self.parts["ppt/presentation.xml"])
        self.ct = etree.fromstring(self.parts["[Content_Types].xml"])
        pres_rels = {r["Id"]: r for r in self.rels("ppt/presentation.xml")}
        self.slides = []  # [(sldId, 파트 이름)] 쪽 순서
        for s in self.pres.find(f"{{{P}}}sldIdLst"):
            self.slides.append((int(s.get("id")), pres_rels[s.get(f"{{{R}}}id")]["part"]))
        self.part_of = dict(self.slides)
        self.page_of = {sid: i + 1 for i, (sid, _) in enumerate(self.slides)}

    def rels(self, part):
        data = self.parts.get(rels_path(part))
        if data is None:
            return []
        out = []
        for el in etree.fromstring(data):
            r = dict(el.attrib)
            if r.get("TargetMode") != "External":
                r["part"] = posixpath.normpath(posixpath.join(posixpath.dirname(part), r["Target"]))
            out.append(r)
        return out

    def content_type(self, part):
        for o in self.ct.findall(f"{{{CT}}}Override"):
            if o.get("PartName") == "/" + part:
                return o.get("ContentType")
        ext = part.rsplit(".", 1)[-1].lower()
        for d in self.ct.findall(f"{{{CT}}}Default"):
            if d.get("Extension").lower() == ext:
                return d.get("ContentType")
        return None

    def layout_name(self, part):
        return etree.fromstring(self.parts[part]).find(f"{{{P}}}cSld").get("name")

    def text_of(self, part):
        return "".join(etree.fromstring(self.parts[part]).itertext())

    def describe(self, rel):
        kind = rel_kind(rel)
        if "part" not in rel:
            return f"ext:{kind}:{rel['Target']}"
        if kind == "slideLayout":
            return "layout:" + self.layout_name(rel["part"])
        if kind == "notesSlide":
            return "notes:" + self.text_of(rel["part"])
        return f"{kind}:" + hashlib.sha256(self.parts[rel["part"]]).hexdigest()

    def fingerprint(self, sid):
        # 내부 번호(rId, 파일 이름)가 달라도 내용이 같으면 같은 값
        part = self.part_of[sid]
        rels = {r["Id"]: r for r in self.rels(part)}
        xml = etree.fromstring(self.parts[part])
        for el in xml.iter():
            for k, v in el.attrib.items():
                if k.startswith(f"{{{R}}}") and v in rels:
                    el.set(k, self.describe(rels[v]))
        body = etree.tostring(xml, method="c14n")
        tail = "\n".join(sorted(self.describe(r) for r in rels.values()))
        return hashlib.sha256(body + tail.encode()).hexdigest()


class Output:
    """CURRENT를 바탕으로 결과 파일의 파트를 고친다."""

    def __init__(self, cur):
        self.cur = cur
        self.names = list(cur.names)
        self.parts = dict(cur.parts)
        self.pres = cur.pres
        self.ct = cur.ct
        self.pres_rels = etree.fromstring(self.parts["ppt/_rels/presentation.xml.rels"])
        self.notes_added = False

    # ---------- 공통 ----------
    def put(self, name, data):
        if name not in self.parts:
            self.names.append(name)
        self.parts[name] = data

    def drop(self, name):
        if name in self.parts:
            del self.parts[name]
            self.names.remove(name)
            for o in self.ct.findall(f"{{{CT}}}Override"):
                if o.get("PartName") == "/" + name:
                    self.ct.remove(o)

    def ensure_type(self, part, ctype):
        ext = part.rsplit(".", 1)[-1].lower()
        for d in self.ct.findall(f"{{{CT}}}Default"):
            if d.get("Extension").lower() == ext:
                if d.get("ContentType") != ctype:
                    self.override(part, ctype)
                return
        etree.SubElement(self.ct, f"{{{CT}}}Default", Extension=ext, ContentType=ctype)

    def override(self, part, ctype):
        etree.SubElement(self.ct, f"{{{CT}}}Override", PartName="/" + part, ContentType=ctype)

    def layouts_by_name(self):
        out = {}
        for n in self.names:
            if n.startswith("ppt/slideLayouts/") and n.endswith(".xml"):
                out.setdefault(self.cur.layout_name(n), []).append(n)
        return out

    def free_name(self, pattern):
        i = 1
        while pattern.format(i) in self.parts:
            i += 1
        return pattern.format(i)

    # ---------- 슬라이드 파트 ----------
    def write_slide(self, work, sid, target):
        """WORK의 슬라이드 sid를 target 파트로 옮긴다. 그림은 복사, 레이아웃은 이름으로 대응."""
        src = work.part_of[sid]
        old_notes = [r for r in self.cur.rels(target) if rel_kind(r) == "notesSlide"] if target in self.parts else []
        layouts = self.layouts_by_name()
        root = etree.Element(f"{{{PR}}}Relationships", nsmap={None: PR})
        used = set()
        for r in work.rels(src):
            kind = rel_kind(r)
            attrs = {"Id": r["Id"], "Type": r["Type"]}
            if "part" not in r:
                attrs.update(Target=r["Target"], TargetMode="External")
            elif kind == "slideLayout":
                name = work.layout_name(r["part"])
                cands = layouts.get(name)
                if not cands:
                    raise MergeError(f"현재 파일에 '{name}' 레이아웃이 없다")
                part = r["part"] if r["part"] in cands else cands[0]
                attrs["Target"] = posixpath.relpath(part, posixpath.dirname(target))
            elif kind == "notesSlide":
                continue  # 노트는 현재 파일의 것을 유지
            elif kind in BINARY_RELS:
                attrs["Target"] = posixpath.relpath(self.copy_media(work, r["part"]), posixpath.dirname(target))
            else:
                raise MergeError(f"작업본 {work.page_of[sid]}쪽: 병합하지 않는 개체 형식({kind})이 있다")
            used.add(r["Id"])
            etree.SubElement(root, f"{{{PR}}}Relationship", **attrs)
        for r in old_notes:
            rid = r["Id"] if r["Id"] not in used else self.fresh_id(used)
            etree.SubElement(root, f"{{{PR}}}Relationship", Id=rid, Type=r["Type"],
                             Target=posixpath.relpath(r["part"], posixpath.dirname(target)))
        if not old_notes and any(rel_kind(r) == "notesSlide" for r in work.rels(src)):
            self.notes_added = True
        self.put(target, work.parts[src])
        self.put(rels_path(target), etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True))

    @staticmethod
    def fresh_id(used):
        i = 1
        while f"rId{i}" in used:
            i += 1
        used.add(f"rId{i}")
        return f"rId{i}"

    def copy_media(self, work, part):
        data = work.parts[part]
        for n in self.names:
            if n.startswith("ppt/media/") and self.parts[n] == data:
                return n
        ext = part.rsplit(".", 1)[-1].lower()
        name = f"ppt/media/merged-{hashlib.sha256(data).hexdigest()[:12]}.{ext}"
        if name not in self.parts:
            self.put(name, data)
            self.ensure_type(name, work.content_type(part))
        return name

    # ---------- 쪽 목록 ----------
    def add_slide(self, work, sid, after_sid):
        target = self.free_name("ppt/slides/slide{}.xml")
        self.write_slide(work, sid, target)
        self.override(target, work.content_type(work.part_of[sid]))
        rid = self.fresh_id({r.get("Id") for r in self.pres_rels})
        etree.SubElement(self.pres_rels, f"{{{PR}}}Relationship", Id=rid,
                         Type=REL_BASE + "slide", Target=posixpath.relpath(target, "ppt"))
        lst = self.pres.find(f"{{{P}}}sldIdLst")
        new_id = max([256] + [int(s.get("id")) for s in lst]) + 1
        el = etree.Element(f"{{{P}}}sldId", id=str(new_id))
        el.set(f"{{{R}}}id", rid)
        self.insert_after(lst, el, after_sid, lambda s: int(s.get("id")))
        for sec_lst in self.pres.iter(f"{{{P14}}}sldIdLst"):
            if after_sid is not None and any(int(s.get("id")) == after_sid for s in sec_lst):
                self.insert_after(sec_lst, etree.Element(f"{{{P14}}}sldId", id=str(new_id)),
                                  after_sid, lambda s: int(s.get("id")))
                break
        else:
            first = next(self.pres.iter(f"{{{P14}}}sldIdLst"), None)
            if first is not None and after_sid is None:
                first.insert(0, etree.Element(f"{{{P14}}}sldId", id=str(new_id)))
        return new_id

    @staticmethod
    def insert_after(lst, el, after_sid, key):
        if after_sid is None:
            lst.insert(0, el)
            return
        for i, s in enumerate(lst):
            if key(s) == after_sid:
                lst.insert(i + 1, el)
                return
        lst.append(el)

    def remove_slide(self, sid):
        part = self.cur.part_of[sid]
        lst = self.pres.find(f"{{{P}}}sldIdLst")
        for s in list(lst):
            if int(s.get("id")) == sid:
                rid = s.get(f"{{{R}}}id")
                lst.remove(s)
                for r in list(self.pres_rels):
                    if r.get("Id") == rid:
                        self.pres_rels.remove(r)
        for sec_lst in self.pres.iter(f"{{{P14}}}sldIdLst"):
            for s in list(sec_lst):
                if int(s.get("id")) == sid:
                    sec_lst.remove(s)
        for r in self.cur.rels(part):
            if rel_kind(r) == "notesSlide":
                self.drop(r["part"])
                self.drop(rels_path(r["part"]))
        self.drop(part)
        self.drop(rels_path(part))

    def drop_unreferenced_media(self):
        used = set()
        for n in self.names:
            if not n.endswith(".rels"):
                continue
            src_dir = posixpath.dirname(posixpath.dirname(n))
            for r in etree.fromstring(self.parts[n]):
                if r.get("TargetMode") != "External":
                    used.add(posixpath.normpath(posixpath.join(src_dir, r.get("Target"))))
        for n in list(self.names):
            if n.startswith("ppt/media/") and n not in used:
                self.drop(n)

    def save(self, path):
        self.parts["ppt/_rels/presentation.xml.rels"] = etree.tostring(self.pres_rels, xml_declaration=True, encoding="UTF-8", standalone=True)
        self.drop_unreferenced_media()
        self.parts["ppt/presentation.xml"] = etree.tostring(self.pres, xml_declaration=True, encoding="UTF-8", standalone=True)
        self.parts["[Content_Types].xml"] = etree.tostring(self.ct, xml_declaration=True, encoding="UTF-8", standalone=True)
        names = ["[Content_Types].xml"] + [n for n in self.names if n != "[Content_Types].xml"]
        fd, tmp = tempfile.mkstemp(suffix=".pptx", dir=os.path.dirname(os.path.abspath(path)))
        os.close(fd)
        try:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
                for n in names:
                    z.writestr(n, self.parts[n])
            # mkstemp는 권한 600으로 만들므로 원래 파일의 권한을 옮김
            if os.path.exists(path):
                shutil.copymode(path, tmp)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)


def lock_file(path):
    d, n = os.path.split(os.path.abspath(path))
    for cand in ("~$" + n, "~$" + n[2:]):
        if os.path.exists(os.path.join(d, cand)):
            return cand
    return None


def merge(base_p, work_p, cur_p, out_p, overwrite_pages):
    lock = lock_file(out_p)
    if lock:
        raise MergeError(f"PowerPoint에서 파일이 열려 있다 ({lock}). 저장하고 닫은 뒤 다시 실행하라")
    base, work, cur = Deck(base_p), Deck(work_p), Deck(cur_p)
    b_ids = [s for s, _ in base.slides]
    w_ids = [s for s, _ in work.slides]
    if [s for s in w_ids if s in base.part_of] != [s for s in b_ids if s in work.part_of]:
        raise MergeError("작업본에서 기존 슬라이드의 순서가 바뀌었다. 순서 변경은 병합하지 않는다")

    changed = [s for s in w_ids if s in base.part_of and work.fingerprint(s) != base.fingerprint(s)]
    added = [s for s in w_ids if s not in base.part_of]
    removed = [s for s in b_ids if s not in work.part_of]

    conflicts = []
    for s in changed:
        page = work.page_of[s]
        if s not in cur.part_of:
            conflicts.append(f"작업본 {page}쪽: 현재 파일에서 삭제된 슬라이드")
        elif cur.fingerprint(s) != base.fingerprint(s) and page not in overwrite_pages:
            conflicts.append(f"작업본 {page}쪽 (현재 파일 {cur.page_of[s]}쪽): 사용자도 수정한 슬라이드")
    for s in removed:
        if s in cur.part_of and cur.fingerprint(s) != base.fingerprint(s):
            conflicts.append(f"원본 {base.page_of[s]}쪽 (현재 파일 {cur.page_of[s]}쪽): 작업본에서 삭제했으나 사용자가 수정한 슬라이드")
    if conflicts:
        raise MergeError("충돌로 병합하지 않았다\n  " + "\n  ".join(conflicts)
                         + "\n  작업본 내용으로 덮어쓰려면 --overwrite <작업본 쪽 번호>")

    out = Output(cur)
    for s in changed:
        out.write_slide(work, s, cur.part_of[s])
    new_ids = {}
    for s in added:
        prev = None
        for p in reversed(w_ids[:w_ids.index(s)]):
            if p in new_ids:
                prev = new_ids[p]
                break
            if p in cur.part_of:
                prev = p
                break
        new_ids[s] = out.add_slide(work, s, prev)
    for s in removed:
        if s in cur.part_of:
            out.remove_slide(s)
    out.save(out_p)

    report = [f"교체 {len(changed)}개: 작업본 " + ", ".join(f"{work.page_of[s]}쪽" for s in changed) if changed else "교체 0개",
              f"추가 {len(added)}개: 작업본 " + ", ".join(f"{work.page_of[s]}쪽" for s in added) if added else "추가 0개",
              f"삭제 {len(removed)}개: 원본 " + ", ".join(f"{base.page_of[s]}쪽" for s in removed) if removed else "삭제 0개"]
    if out.notes_added:
        report.append("주의: 새로 추가한 노트는 옮기지 않았다")
    return report


def main():
    ap = argparse.ArgumentParser(description="작업본에서 바뀐 슬라이드만 최신 파일에 병합한다")
    ap.add_argument("base")
    ap.add_argument("work")
    ap.add_argument("current")
    ap.add_argument("-o", "--output", help="출력 경로 (기본: CURRENT에 덮어씀)")
    ap.add_argument("--overwrite", type=int, action="append", default=[], metavar="쪽",
                    help="충돌이 나도 작업본 내용으로 덮어쓸 작업본 쪽 번호")
    a = ap.parse_args()
    try:
        for line in merge(a.base, a.work, a.current, a.output or a.current, set(a.overwrite)):
            print(line)
    except MergeError as e:
        print(e, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
