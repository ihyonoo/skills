#!/usr/bin/env python3
"""한글과 영문이 한 덩어리(run)로 저장된 글을 나눠, 각각 한글 글꼴과 영문 글꼴로 보이게 한다.

사용: python3 split_fonts.py <pptx 파일> [--pages 쪽번호]
- 한글은 ko-KR, 영문과 숫자는 en-US로 표시. 기호와 공백은 앞 글자를 따름
- 한글 자리에 지정된 영문 글꼴과 영문 자리에 지정된 한글 글꼴을 지워 테마의 글꼴을 쓰게 함
- 다시 실행해도 결과가 같음. 파일을 읽지 못하면 종료 코드 2
"""
import argparse
import copy
import re
import sys

from pptx import Presentation

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
KOREAN = "\u1100-\u11FF\u3130-\u318F\uAC00-\uD7A3\u4E00-\u9FFF"
LATIN = "A-Za-z0-9\u00C0-\u024F"
LANGS = {"ko": ("ko-KR", "en-US"), "en": ("en-US", "ko-KR")}
# 한글 글자가 없는 글꼴
LATIN_FONTS = {"Arial", "Calibri", "Cambria", "Cambria Math", "Consolas", "Courier New", "Helvetica",
               "Menlo", "Times New Roman", "Verdana", "+mj-lt", "+mn-lt"}
# 이름에 한글이 없는 한글 글꼴
KOREAN_FONTS = {"Malgun Gothic", "Apple SD Gothic Neo", "Noto Sans KR", "NanumGothic", "+mj-ea", "+mn-ea"}


def split(text):
    """[(종류, 글)]. 종류는 ko(한글), en(영문과 숫자), 둘 다 없으면 None"""
    parts = []
    for ch in text:
        kind = "ko" if re.match(f"[{KOREAN}]", ch) else "en" if re.match(f"[{LATIN}]", ch) else None
        if parts and (kind is None or parts[-1][0] in (None, kind)):
            parts[-1] = (parts[-1][0] or kind, parts[-1][1] + ch)
        else:
            parts.append((kind, ch))
    return parts


def needs_fix(run):
    """나누거나 언어 표시, 글꼴을 고쳐야 하는 run인지"""
    kinds = split(run.findtext(f"{A}t") or "")
    if len(kinds) > 1:
        return True
    if not kinds or kinds[0][0] is None:
        return False
    rpr = run.find(f"{A}rPr")
    return rpr is None or rpr.get("lang") != LANGS[kinds[0][0]][0] or bool(swapped_fonts(rpr))


def swapped_fonts(rpr):
    """한글 자리(ea)의 영문 글꼴과 영문 자리(latin)의 한글 글꼴"""
    latin, ea = rpr.find(f"{A}latin"), rpr.find(f"{A}ea")
    found = []
    if ea is not None and ea.get("typeface") in LATIN_FONTS:
        found.append(ea)
    if latin is not None and (latin.get("typeface") in KOREAN_FONTS or re.search(f"[{KOREAN}]", latin.get("typeface"))):
        found.append(latin)
    return found


def fix(run):
    for kind, text in split(run.findtext(f"{A}t")):
        part = copy.deepcopy(run)
        part.find(f"{A}t").text = text
        rpr = part.find(f"{A}rPr")
        if rpr is None:
            rpr = part.makeelement(f"{A}rPr")
            part.insert(0, rpr)
        rpr.set("lang", LANGS[kind][0])
        rpr.set("altLang", LANGS[kind][1])
        for font in swapped_fonts(rpr):
            rpr.remove(font)
        run.addprevious(part)
    run.getparent().remove(run)


def parse_pages(text):
    """"3,5-7" 형식의 쪽 번호"""
    pages = set()
    for part in text.split(","):
        found = re.fullmatch(r"\s*(\d+)\s*(?:-\s*(\d+)\s*)?", part)
        first, last = (int(found[1]), int(found[2] or found[1])) if found else (0, 0)
        if not 1 <= first <= last:
            raise argparse.ArgumentTypeError(f"쪽 번호 형식이 잘못됨: {part} (예: 3,5-7)")
        pages.update(range(first, last + 1))
    return pages


def main():
    parser = argparse.ArgumentParser(description="한글과 영문의 글꼴 나누기")
    parser.add_argument("deck")
    parser.add_argument("--pages", type=parse_pages, metavar="쪽번호", help="고칠 쪽. 예: 3,5-7. 없으면 모든 쪽")
    args = parser.parse_args()
    try:
        prs = Presentation(args.deck)
    except Exception as e:
        print(f"파일을 읽지 못함: {args.deck} ({e})", file=sys.stderr)
        return 2
    targets = [run for number, slide in enumerate(prs.slides, 1) if not args.pages or number in args.pages
               for run in slide._element.iter(f"{A}r") if needs_fix(run)]
    for run in targets:
        fix(run)
    if targets:
        prs.save(args.deck)
    print(f"한글과 영문을 나눈 곳: {len(targets)}곳")
    return 0


if __name__ == "__main__":
    sys.exit(main())
