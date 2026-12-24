#!/usr/bin/env python3
"""원본 논문 PDF와 번역 PDF를 비교한다.

사용법: check_translation.py <원본.pdf> <번역.pdf> [--pairs <폴더>]
- 위반: 고쳐야 하는 것. 하나라도 있으면 종료 코드 1
- 확인: 눈으로 보고 판단할 것. 종료 코드에 영향 없음
- --pairs: 쪽마다 원본과 번역을 나란히 놓은 PNG를 폴더에 만든다
"""
import argparse
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pymupdf

SIZE_TOLERANCE = 1  # pt
ENGLISH_RUN = 8  # 이어지는 영어 낱말이 이만큼이면 번역하지 않은 문장으로 본다
EDGE_TOLERANCE = 6  # pt
GLOSS_LIMIT = 2  # 초록과 본문에서 한 번씩
PAIR_DPI = 100
INK_DPI = 72
INK_LEVEL = 160  # 이보다 어두우면 인쇄된 것으로 본다 (0~255)

# 언어가 바뀌어도 남는 표지: 인용 번호, 수식 번호, 두 자리 이상 숫자
ANCHOR = re.compile(r"\[\d+\]|\(\d+\)|\d{2,}")
ENGLISH = re.compile(r"(?:[A-Za-z][A-Za-z'’-]*[,;:.]?\s+){%d,}[A-Za-z]+" % (ENGLISH_RUN - 1))
GLOSS = re.compile(r"[가-힣]\(([A-Za-z][A-Za-z -]{2,})\)")
REFERENCES = re.compile(r"^\s*(?:[\dIVX]+\.?\s*)?(?:참고\s*문헌|References)\s*$", re.I)
APPENDIX = re.compile(r"^\s*(?:부록|Appendix)", re.I)


def anchors(page):
    return Counter(ANCHOR.findall(re.sub(r"\s+", " ", page.get_text())))


def body_texts(doc):
    """쪽별 본문 글. 참고문헌은 영어로 두므로 뺀다"""
    texts, in_references = [], False
    for page in doc:
        kept = []
        for line in page.get_text().splitlines():
            if REFERENCES.match(line):
                in_references = True
            elif APPENDIX.match(line):
                in_references = False
            if not in_references:
                kept.append(line)
        texts.append(re.sub(r"\s+", " ", " ".join(kept)))
    return texts


def check_format(src, dst):
    if len(src) != len(dst):
        yield "위반", "-", "쪽 수", f"원본 {len(src)}쪽, 번역 {len(dst)}쪽"
    # 스캔본은 쪽마다 크기가 달라 원본의 최소~최대 범위로 비교한다
    widths, heights = [p.rect.width for p in src], [p.rect.height for p in src]
    for n, page in enumerate(dst, 1):
        width, height = page.rect.width, page.rect.height
        if not (min(widths) - SIZE_TOLERANCE <= width <= max(widths) + SIZE_TOLERANCE
                and min(heights) - SIZE_TOLERANCE <= height <= max(heights) + SIZE_TOLERANCE):
            yield "위반", n, "쪽 크기", (
                f"원본 {min(widths):.0f}~{max(widths):.0f}×{min(heights):.0f}~{max(heights):.0f}, "
                f"번역 {width:.0f}×{height:.0f}")
    fonts = {f[3] for page in dst for f in page.get_fonts() if f[1] == "n/a" and f[2] != "Type3"}
    for name in sorted(fonts):
        yield "위반", "-", "글꼴", f"PDF에 포함되지 않음: {name}"
    for n, page in enumerate(dst, 1):
        # 글꼴에 없는 글자는 글리프 번호가 0이다
        if count := sum(char[1] == 0 for span in page.get_texttrace() for char in span["chars"]):
            yield "위반", n, "깨진 글자", f"글꼴에 없는 글자 {count}개"


def text_lines(page):
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            if text := "".join(span["text"] for span in line["spans"]).strip():
                yield pymupdf.Rect(line["bbox"]), text


def printed_area(page):
    """글자 인식 결과가 아니라 실제로 그려진 영역. 스캔본에도 쓸 수 있다"""
    pix = page.get_pixmap(dpi=INK_DPI, colorspace=pymupdf.csGRAY)
    rows = [y for y in range(pix.height) if min(pix.samples[y * pix.stride:(y + 1) * pix.stride]) < INK_LEVEL]
    columns = [x for x in range(pix.width) if min(pix.samples[x::pix.stride]) < INK_LEVEL]
    if not rows:
        return pymupdf.Rect()
    return pymupdf.Rect(columns[0], rows[0], columns[-1] + 1, rows[-1] + 1) * (72 / INK_DPI)


def check_overflow(src, dst):
    """원본 전체의 인쇄 영역을 벗어난 줄"""
    area = pymupdf.Rect()
    for page in src:
        area |= printed_area(page)
    if area.is_empty:
        return
    area += (-EDGE_TOLERANCE, -EDGE_TOLERANCE, EDGE_TOLERANCE, EDGE_TOLERANCE)
    for n, page in enumerate(dst, 1):
        # 근호처럼 글꼴 상자만 큰 글자를 넘침으로 보지 않는다
        if printed_area(page) in area:
            continue
        for box, text in text_lines(page):
            if box not in area:
                yield "위반", n, "글 영역 넘침", text[:40]


def check_anchors(src, dst):
    """표지가 다른 쪽에 있으면 쪽 밀림, 어디에도 없으면 누락"""
    missing, extra = {}, defaultdict(list)
    for n in range(max(len(src), len(dst))):
        a = anchors(src[n]) if n < len(src) else Counter()
        b = anchors(dst[n]) if n < len(dst) else Counter()
        missing[n + 1] = a - b
        for token in (b - a).elements():
            extra[token].append(n + 1)
    for n, tokens in missing.items():
        shifted, lost = defaultdict(list), []
        for token in tokens.elements():
            if extra[token]:
                target = min(extra[token], key=lambda page: abs(page - n))
                extra[token].remove(target)
                shifted[target].append(token)
            else:
                lost.append(token)
        for target, moved in sorted(shifted.items()):
            yield "확인", n, "쪽 밀림", f"{n}쪽 → {target}쪽: {', '.join(moved)}"
        if lost:
            yield "확인", n, "누락", f"번역본에 없음: {', '.join(lost)}"


def check_text(dst):
    texts = body_texts(dst)
    for n, text in enumerate(texts, 1):
        for match in ENGLISH.finditer(text):
            # 수식 기호가 이어진 것은 뺀다
            if len(re.findall(r"[A-Za-z]{3,}", match.group())) >= ENGLISH_RUN // 2:
                yield "확인", n, "번역 안 된 영어", match.group()[:80]
    glosses = defaultdict(list)
    for n, text in enumerate(texts, 1):
        for term in GLOSS.findall(text):
            glosses[term.lower()].append(n)
    for term, pages in glosses.items():
        if len(pages) > GLOSS_LIMIT:
            yield "확인", pages[GLOSS_LIMIT], "병기 반복", f"{term}: {', '.join(map(str, pages))}쪽"


def write_pairs(src, dst, folder):
    folder.mkdir(parents=True, exist_ok=True)
    for n in range(max(len(src), len(dst))):
        rects = [doc[n].rect if n < len(doc) else pymupdf.Rect() for doc in (src, dst)]
        sheet = pymupdf.open()
        page = sheet.new_page(width=rects[0].width + rects[1].width, height=max(r.height for r in rects))
        left = 0
        for doc, rect in zip((src, dst), rects):
            if n < len(doc):
                page.show_pdf_page(rect + (left, 0, left, 0), doc, n)
            left += rect.width
        page.get_pixmap(dpi=PAIR_DPI).save(folder / f"{n + 1:02}.png")


def main():
    parser = argparse.ArgumentParser(description="원본 논문 PDF와 번역 PDF를 비교한다")
    parser.add_argument("source", type=Path)
    parser.add_argument("translation", type=Path)
    parser.add_argument("--pairs", type=Path, help="나란히 비교 이미지를 만들 폴더")
    args = parser.parse_args()
    for path in (args.source, args.translation):
        if not path.is_file():
            print(f"파일이 없다: {path}", file=sys.stderr)
            return 2

    src, dst = pymupdf.open(args.source), pymupdf.open(args.translation)
    found = [*check_format(src, dst), *check_overflow(src, dst), *check_anchors(src, dst), *check_text(dst)]
    for kind, page, rule, message in found:
        print(f"[{kind}] {page if page == '-' else f'{page}쪽'} {rule}: {message}")
    violations = sum(kind == "위반" for kind, *_ in found)
    print(f"위반 {violations}건, 확인 {len(found) - violations}건")
    if args.pairs:
        write_pairs(src, dst, args.pairs)
        print(f"비교 이미지: {args.pairs}")
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
