#!/usr/bin/env python3
"""lab-pptx 규칙 중 기계로 판정할 수 있는 것을 검사한다.

사용: python3 check_deck.py <pptx 파일> [--size 요소=크기 ...] [--translation 쪽번호]
- 위반: 고쳐야 하는 것. 하나라도 있으면 종료 코드 1
- 확인: 눈으로 보고 판단할 것. 종료 코드에 영향 없음
- 파일을 읽지 못하면 종료 코드 2
"""
import argparse
import re
import sys

from lxml import etree
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE, PP_PLACEHOLDER
from pptx.opc.constants import RELATIONSHIP_TYPE
from pptx.util import Inches

from split_fonts import needs_fix, parse_pages

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"

# 쪽 높이 7.5인치 기준 글자 크기(pt)
SIZES = {"제목": 24, "1단계": 20, "2단계": 16, "3단계": 14, "표": 12, "캡션": 10, "약어": 9}
BASE_HEIGHT = Inches(7.5)
BULLETS = ["❖", "•", "−"]

TITLE_TYPES = {PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE, PP_PLACEHOLDER.VERTICAL_TITLE}
FOOTER_TYPES = {PP_PLACEHOLDER.DATE, PP_PLACEHOLDER.FOOTER, PP_PLACEHOLDER.SLIDE_NUMBER}
CONTENTS = re.compile(r"(목차|차례|contents|table of contents|index)", re.I)
CLOSING = re.compile(r"(.*감사합니다|thank you.*|q\s*&\s*a)[.!]*", re.I)
CONTINUED = re.compile(r"\s*\(계속\)$")

# [1] 같은 참고문헌 번호는 캡션이 아님
CAPTION = re.compile(r"\[(?!\d+\])[^\]]+\]")
# 뜻이 영어면 약어, 한국어면 수식 기호. 괄호 안의 한국어 설명은 허용
DEFINITION = re.compile(r"(\S{2,}):\s+[A-Za-z][^가-힣(]*(\(.*\))?")
# 대문자가 둘 이상인 7자 이하 단어를 약어로 봄. 더 길면 보통 단어나 제품 이름
WORD = re.compile(r"[A-Za-z][A-Za-z0-9]*")
ACRONYM_MAX = 7
ROMAN = re.compile(r"[IVX]+")
TYPED_BULLET = re.compile(r"[❖•·▪■●○◦✓✔➢►▶\-–−*]\s")
EMOJI = re.compile("[\U0001F300-\U0001FAFF\U0001F1E6-\U0001F1FF\u23E9-\u23F3"
                   "\u2705\u274C\u26A0\u2B50\u2728\u2764\uFE0F]")

# 서술형 종결. 요로 끝나는 명사와 다로 끝나는 명사는 뺌
YO_END = re.compile(r"[가-힣]요$|죠$")
YO_NOUN = re.compile(r"[필중주개수소강동민긴]요$")
DA_NOUN = re.compile(r"((^|\s)(바다|판다)|람다|캐나다|마다|\S보다)$")
# 다 앞 글자가 이 받침(ㄴ, ㄶ, ㅄ, ㅆ)이거나 이 글자면 종결 어미로 확정
DA_FINALS = {4, 6, 18, 20}
DA_STEMS = set("이하되니")

ROUNDED = {"roundRect", "round1Rect", "round2SameRect", "round2DiagRect", "snipRoundRect",
           "flowChartAlternateProcess", "wedgeRoundRectCallout"}
EFFECTS = {"outerShdw": "그림자", "innerShdw": "그림자", "prstShdw": "그림자", "glow": "발광",
           "reflection": "반사"}


# ---------- 도형 읽기 ----------

def unwrap_equations(slide):
    """수식이 든 도형을 감싼 mc:AlternateContent를 풀어 python-pptx가 읽게 한다. 메모리에서만 바꾼다"""
    for outer in list(slide.shapes._spTree.iter(f"{MC}AlternateContent")):
        for element in outer.findall(f"{MC}Choice/*"):
            outer.addprevious(element)
        outer.getparent().remove(outer)


def walk(shapes):
    for shape in shapes:
        yield shape
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from walk(shape.shapes)


def clean(text):
    return " ".join(text.split())


def paragraphs(shape):
    """(문단, 글) 목록. 빈 문단은 뺀다"""
    if shape.has_text_frame:
        frames = [shape.text_frame]
    elif getattr(shape, "has_table", False) and shape.has_table:
        frames = [cell.text_frame for row in shape.table.rows for cell in row.cells]
    else:
        frames = []
    return [(p, clean(p.text)) for f in frames for p in f.paragraphs if p.text.strip()]


def level_styles(shape, level, defaults, master_styles):
    """개체 틀이 물려받는 단계별 서식을 가까운 것부터 낸다"""
    tag = f"{A}lvl{level + 1}pPr"
    current = shape
    while current is not None:
        style = current._element.find(f"{P}txBody/{A}lstStyle/{tag}")
        if style is not None:
            yield style
        current = getattr(current, "_base_placeholder", None)
    if shape.is_placeholder:
        name = "titleStyle" if shape.placeholder_format.type in TITLE_TYPES else "bodyStyle"
        style = master_styles.find(f"{P}{name}/{tag}")
        if style is not None:
            yield style
    if defaults is not None and defaults.find(tag) is not None:
        yield defaults.find(tag)


def run_size(run, paragraph, styles):
    if run.font.size is not None:
        return run.font.size.pt
    own = paragraph._p.find(f"{A}pPr")
    for style in ([own] if own is not None else []) + styles:
        rpr = style.find(f"{A}defRPr")
        if rpr is not None and rpr.get("sz"):
            return int(rpr.get("sz")) / 100
    return 18.0


def bullet(paragraph, styles):
    """글머리기호. 번호면 "번호", 없으면 None"""
    ppr = paragraph._p.find(f"{A}pPr")
    for source in ([ppr] if ppr is not None else []) + styles:
        if source.find(f"{A}buNone") is not None:
            return None
        if source.find(f"{A}buAutoNum") is not None:
            return "번호"
        char = source.find(f"{A}buChar")
        if char is not None:
            font = source.find(f"{A}buFont")
            wingdings = font is not None and font.get("typeface") == "Wingdings"
            return "❖" if wingdings and char.get("char") == "v" else char.get("char")
    return None


# ---------- 글 판정 ----------

def sentence_ending(text):
    """서술형 종결이면 True, 명사일 수 있으면 None, 아니면 False"""
    text = text.rstrip(".!? ")
    if YO_END.search(text):
        return not YO_NOUN.search(text)
    if not text.endswith("다") or DA_NOUN.search(text):
        return False
    before = text[-2:-1]
    if before in DA_STEMS or ("가" <= before <= "힣" and (ord(before) - ord("가")) % 28 in DA_FINALS):
        return True
    return None


def is_acronym(word):
    return sum(c.isupper() for c in word) >= 2


def acronyms(text):
    words = (w.removesuffix("s") for w in WORD.findall(text))
    return [w for w in dict.fromkeys(words) if is_acronym(w) and len(w) <= ACRONYM_MAX and not ROMAN.fullmatch(w)]


def definitions(shape):
    """글상자의 줄마다 정의한 약어. 정의가 아닌 줄은 None"""
    lines = [clean(line) for p in shape.text_frame.paragraphs for line in re.split(r"[\v\n]", p.text)]
    matches = [DEFINITION.fullmatch(line) for line in lines if line]
    return [m[1] if m and is_acronym(m[1]) else None for m in matches]


# ---------- 쪽 읽기 ----------

class Page:
    def __init__(self, number, slide, width, height):
        self.number = number
        self.shapes = list(walk(slide.shapes))
        self.title = self.body = None
        self.notes, self.others = [], []
        self.bodies = []
        for shape in self.shapes:
            kind = shape.placeholder_format.type if shape.is_placeholder else None
            if kind in FOOTER_TYPES:
                continue
            if kind in TITLE_TYPES:
                self.title = shape
            elif shape.has_text_frame and self._is_note(shape, width, height):
                self.notes.append(shape)
            elif shape.has_text_frame and self._is_body(shape):
                self.bodies.append(shape)
            else:
                self.others.append(shape)
        self.title_text = clean(self.title.text_frame.text) if self.title is not None else ""
        self.topics = [t for s in self.bodies for p, t in paragraphs(s) if p.level == 0]
        self.captions = [t for s in self.others if s.has_text_frame
                         for _, t in paragraphs(s) if CAPTION.fullmatch(t)]
        texts = [t for s in self.shapes for _, t in paragraphs(s)]
        closing = bool(CLOSING.fullmatch(self.title_text)) or (
            len(texts) <= 3 and any(CLOSING.fullmatch(t) for t in texts))
        self.skipped = number == 1 or bool(CONTENTS.fullmatch(self.title_text)) or closing
        self.references = self.title_text.startswith("참고문헌")

    @staticmethod
    def _is_note(shape, width, height):
        """약어, 기호, 참고문헌 자리: 제목 줄 오른쪽 위이거나 약어 정의만 있는 글상자"""
        if shape.top is not None and shape.top < height * 0.12 and shape.left + shape.width / 2 > width / 2:
            return True
        names = definitions(shape)
        return bool(names) and all(names)

    @staticmethod
    def _is_body(shape):
        texts = paragraphs(shape)
        if shape.is_placeholder:
            return not texts or not all(CAPTION.fullmatch(t) for _, t in texts)
        # 개체 틀 없이 글상자로 만든 본문: ❖로 시작하는 문단이 있음
        return any(t.startswith(BULLETS[0]) or bullet(p, list(level_styles(shape, p.level, None, None))) == BULLETS[0]
                   for p, t in texts)

    def content(self):
        """약어 자리를 뺀 (도형, 문단, 글)"""
        for shape in [self.title, *self.bodies, *self.others]:
            if shape is not None:
                for p, text in paragraphs(shape):
                    yield shape, p, text


# ---------- 검사 ----------

class Checker:
    def __init__(self, prs, sizes, translation):
        self.prs = prs
        self.scale = prs.slide_height / BASE_HEIGHT
        self.expected = {k: sizes.get(k, v * self.scale) for k, v in SIZES.items()}
        self.translation = translation
        self.defaults = prs.part._element.find(f"{P}defaultTextStyle")
        for slide in prs.slides:
            unwrap_equations(slide)
        self.pages = [Page(i, s, prs.slide_width, prs.slide_height) for i, s in enumerate(prs.slides, 1)]
        self.found = []
        self.sizes_reported = set()

    def report(self, page, rule, message, violation=True):
        item = (page.number, "위반" if violation else "확인", rule, message)
        if item not in self.found:
            self.found.append(item)

    def run(self):
        previous = None
        for page, slide in zip(self.pages, self.prs.slides):
            master = slide.slide_layout.slide_master
            self.check_fonts(page, slide)
            if not page.skipped:
                if page.title is None:
                    self.report(page, "구조", "제목 개체 틀 없음: 제목은 검사하지 못함", violation=False)
                self.check_text(page, master._element.find(f"{P}txStyles"))
                self.check_captions(page)
                if previous is not None:
                    self.check_continued(page, previous)
                self.check_design(page, master)
                previous = page
        self.check_abbreviations()
        return sorted(self.found, key=lambda f: f[0])

    # 글자 크기, 글머리기호, 문체

    def check_text(self, page, master_styles):
        def styles_of(shape, p):
            return list(level_styles(shape, p.level, self.defaults, master_styles))

        for shape in page.notes:
            for p, _ in paragraphs(shape):
                self.check_size(page, "약어", p, styles_of(shape, p))
        for shape, p, text in page.content():
            styles = styles_of(shape, p)
            if EMOJI.search(text):
                self.report(page, "디자인", f"이모지: {text}")
            ending = sentence_ending(text)
            if ending is not False and page.number not in self.translation:
                self.report(page, "문체", f"서술형 종결: {text}", violation=ending is True)
            if shape is page.title:
                self.check_size(page, "제목", p, styles)
            elif shape in page.bodies:
                self.check_body(page, p, text, styles)
            elif not shape.has_text_frame:
                self.check_size(page, "표", p, styles)
            elif CAPTION.fullmatch(text):
                self.check_size(page, "캡션", p, styles)
        for shape in [page.title, *page.bodies]:
            fit = shape._element.find(f".//{A}normAutofit") if shape is not None else None
            if fit is not None and fit.get("fontScale", "100000") != "100000":
                self.report(page, "글자 크기", f"자동 축소 {int(fit.get('fontScale')) / 1000:g}%: 문구를 줄이거나 쪽을 나눌 것")

    def check_size(self, page, role, paragraph, styles):
        expected = self.expected[role]
        for run in paragraph.runs:
            size = run_size(run, paragraph, styles)
            key = (page.number, role, size)
            if run.text.strip() and abs(size - expected) > 0.1 and key not in self.sizes_reported:
                self.sizes_reported.add(key)
                self.report(page, "글자 크기", f"{role} {size:g}pt (기준 {expected:g}pt): {clean(run.text)}")

    def check_body(self, page, paragraph, text, styles):
        if page.references:
            self.check_size(page, "3단계", paragraph, styles)
            if bullet(paragraph, styles) is not None:
                self.report(page, "글머리기호", f"참고문헌 목록에는 기호 없이 번호만: {text}")
            return
        if paragraph.level >= len(BULLETS):
            self.report(page, "글머리기호", f"{paragraph.level + 1}단계 사용: {text}")
            return
        self.check_size(page, f"{paragraph.level + 1}단계", paragraph, styles)
        if TYPED_BULLET.match(text):
            self.report(page, "글머리기호", f"기호를 글자로 입력: {text}")
            return
        mark, expected = bullet(paragraph, styles), BULLETS[paragraph.level]
        if mark is None:
            self.report(page, "글머리기호", f"기호 없음: {text}", violation=False)
        elif mark != expected and not (mark == "번호" and paragraph.level > 0):
            self.report(page, "글머리기호", f"{paragraph.level + 1}단계 기호 {mark} (기준 {expected}): {text}")

    # 글꼴

    def check_fonts(self, page, slide):
        mixed = [clean(r.findtext(f"{A}t")) for r in slide._element.iter(f"{A}r") if needs_fix(r)]
        if mixed:
            self.report(page, "글꼴", f"한글과 영문의 글꼴이 나뉘지 않은 곳 {len(mixed)}개(split_fonts.py로 고칠 것): {mixed[0]}")

    # 캡션

    def check_captions(self, page):
        area = self.prs.slide_width * self.prs.slide_height
        figures = [s for s in page.others if not s.has_text_frame and (
            getattr(s, "has_table", False) or getattr(s, "has_chart", False)
            # 작은 아이콘과 쪽 전체를 덮는 배경은 뺌
            or (s.shape_type in (MSO_SHAPE_TYPE.PICTURE, MSO_SHAPE_TYPE.PLACEHOLDER)
                and 0.04 < s.width * s.height / area < 0.8))]
        drawn = [s for s in page.others if s.shape_type in (MSO_SHAPE_TYPE.AUTO_SHAPE, MSO_SHAPE_TYPE.LINE)]
        if figures and not page.captions:
            self.report(page, "캡션", f"그림·표 {len(figures)}개에 캡션 없음")
        elif len(page.captions) < len(figures):
            self.report(page, "캡션", f"그림·표 {len(figures)}개, 캡션 {len(page.captions)}개", violation=False)
        elif len(drawn) >= 4 and not page.captions:
            self.report(page, "캡션", "도형으로 그린 그림이면 캡션 필요", violation=False)

    # (계속)

    def check_continued(self, page, previous):
        if page.title_text.startswith("부록"):
            return
        pairs = [("제목", previous.title_text, page.title_text)]
        if previous.topics and page.topics:
            pairs.append(("주제", previous.topics[-1], page.topics[0]))
        for name, before, now in pairs:
            base = CONTINUED.sub("", now)
            if base and base == CONTINUED.sub("", before) and now != f"{base}(계속)":
                self.report(page, "계속", f"이어지는 {name}은 '{base}(계속)': {now}")
            elif name == "제목" and base != now and base != CONTINUED.sub("", before):
                self.report(page, "계속", f"앞쪽과 다른 제목인데 (계속)이 있음: {now}")

    # 약어

    def check_abbreviations(self):
        defined = {}
        for page in self.pages:
            if page.skipped:
                continue
            for name in (n for shape in page.notes for n in definitions(shape) if n):
                if name in defined:
                    self.report(page, "약어", f"{name}: {defined[name].number}쪽에 이미 적음")
                else:
                    defined[name] = page
        pages = [(p, " ".join(t for _, _, t in p.content())) for p in self.pages if not p.skipped]
        for name, page in defined.items():
            word = re.compile(rf"(?<![A-Za-z0-9]){re.escape(name)}(?:s?)(?![A-Za-z0-9])")
            first = next((p for p, text in pages if word.search(text)), None)
            if first is not None and first is not page:
                self.report(first, "약어", f"{name}: 처음 나온 쪽은 여기인데 {page.number}쪽에 적음")
        seen = {name.removesuffix("s") for name in defined}
        for page, text in pages:
            if page.references:
                continue
            # 기호의 뜻을 적은 줄(K_A, K_B: ...)의 앞부분
            for note in (t for s in page.notes for _, t in paragraphs(s) if ":" in t):
                seen.update(acronyms(note.partition(":")[0]))
            missing = [w for w in acronyms(text) if w not in seen]
            seen.update(missing)
            if missing:
                self.report(page, "약어", f"뜻이 적히지 않음: {', '.join(missing)}", violation=False)

    # 도형 디자인

    def check_design(self, page, master):
        theme = etree.fromstring(master.part.part_related_by(RELATIONSHIP_TYPE.THEME).blob)
        theme_effects = theme.findall(f".//{A}effectStyleLst/{A}effectStyle")
        for shape in page.shapes:
            if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
                continue
            element, name = shape._element, shape.name
            geometry = element.find(f"{P}spPr/{A}prstGeom")
            if geometry is not None and geometry.get("prst") in ROUNDED:
                self.report(page, "디자인", f"둥근 모서리: {name}")
            for label in self.effects(element, theme_effects):
                self.report(page, "디자인", f"{label} 효과: {name}")
            if element.find(f"{P}spPr/{A}gradFill") is not None:
                self.report(page, "디자인", f"그라데이션: {name}")
            color = element.find(f"{P}spPr/{A}solidFill/{A}srgbClr")
            if color is not None and is_pale(color.get("val")):
                self.report(page, "디자인", f"연한 배경색 {color.get('val')}: {name}", violation=False)

    @staticmethod
    def effects(element, theme_effects):
        labels = {EFFECTS[tag] for tag in EFFECTS if element.find(f".//{A}{tag}") is not None}
        ref = element.find(f"{P}style/{A}effectRef")
        own = element.find(f"{P}spPr/{A}effectLst")
        # effectLst가 없으면 도형 스타일이 가리키는 테마 효과를 물려받음
        if own is None and ref is not None and 0 < int(ref.get("idx")) <= len(theme_effects):
            style = theme_effects[int(ref.get("idx")) - 1]
            labels |= {EFFECTS[tag] for tag in EFFECTS if style.find(f".//{A}{tag}") is not None}
        return sorted(labels)


def is_pale(value):
    """흰색과 회색을 뺀 밝은 색"""
    rgb = [int(value[i:i + 2], 16) for i in (0, 2, 4)]
    return min(rgb) >= 200 and max(rgb) - min(rgb) > 6


# ---------- 명령줄 ----------

def parse_size(text):
    name, _, value = text.partition("=")
    if name not in SIZES:
        raise argparse.ArgumentTypeError(f"요소는 {', '.join(SIZES)} 중 하나")
    return name, float(value)


def main():
    parser = argparse.ArgumentParser(description="lab-pptx 규칙 검사")
    parser.add_argument("deck")
    parser.add_argument("--size", type=parse_size, action="append", default=[], metavar="요소=크기",
                        help="요청에서 직접 지정한 글자 크기. 예: 2단계=18")
    parser.add_argument("--translation", type=parse_pages, default=set(), metavar="쪽번호",
                        help="원문 번역이라 서술형을 허용할 쪽. 예: 3,5-7")
    args = parser.parse_args()
    try:
        prs = Presentation(args.deck)
    except Exception as e:
        print(f"파일을 읽지 못함: {args.deck} ({e})", file=sys.stderr)
        return 2
    found = Checker(prs, dict(args.size), args.translation).run()
    for number, kind, rule, message in found:
        print(f"{kind} {number}쪽 [{rule}] {message}")
    violations = sum(kind == "위반" for _, kind, _, _ in found)
    print(f"위반 {violations}건, 확인 {len(found) - violations}건")
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
