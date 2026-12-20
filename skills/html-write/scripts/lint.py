#!/usr/bin/env python3
"""html-write 문서의 개조식 문체와 구조를 검사한다.

사용: python3 lint.py <html 파일>
- 완성 문서면 <main> 안만, 본문 조각이면 전체를 검사
- 위반이 있으면 목록을 출력하고 종료 코드 1
"""
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

# 문장으로 읽지 않는 영역
SKIP_TAGS = {"pre", "code", "kbd", "samp", "script", "style", "svg", "math", "blockquote", "textarea"}
SKIP_CLASSES = {"eq", "mermaid"}
# 줄을 끊는 요소. 이 밖의 태그(strong, a, span, sub 등)는 같은 줄로 이어 읽음
BLOCK_TAGS = {
    "address", "article", "aside", "br", "caption", "dd", "details", "div", "dl", "dt",
    "figcaption", "figure", "footer", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr",
    "label", "li", "main", "nav", "ol", "p", "pre", "section", "summary", "table", "tbody", "td",
    "tfoot", "th", "thead", "tr", "ul",
}
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

# 서술형 종결: ~다, ~습니다, ~해요 류, ~죠
# "필요" "중요" "요약"처럼 요로 끝나는 명사는 걸리지 않게 요 앞 글자를 한정
SENTENCE_END = re.compile(r"(다|[어아해애에예세네군지걸래대나까]요|죠)[.!?]?$")
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
# 다로 끝나는 명사·조사. 마지막 단어가 이것으로 끝나면 종결 어미가 아님
NOT_ENDING_IN_DA = ("람다", "바다", "판다", "캐나다", "마다", "보다")


class _Checker(HTMLParser):
    def __init__(self, scoped):
        super().__init__(convert_charrefs=True)
        self.scoped = scoped  # True면 <main> 안만 검사
        self.stack = []
        self.buf = []
        self.buf_line = None
        self.violations = []
        self.ids = set()

    # ---------- 상태 ----------

    def _in_scope(self):
        return not self.scoped or any(e["tag"] == "main" for e in self.stack)

    def _skipping(self):
        return any(e["skip"] for e in self.stack)

    def _report(self, line, msg):
        self.violations.append((line, msg))

    # ---------- 문장 ----------

    def _flush(self):
        text = " ".join("".join(self.buf).split())
        line = self.buf_line
        self.buf, self.buf_line = [], None
        if not text:
            return
        for sentence in SENTENCE_SPLIT.split(text):
            sentence = sentence.strip()
            if not SENTENCE_END.search(sentence):
                continue
            last_word = sentence.rstrip(".!?").split()[-1]
            if last_word.endswith(NOT_ENDING_IN_DA):
                continue
            self._report(line, f"서술형 종결: {text}")
            return

    def handle_data(self, data):
        if not self._in_scope() or self._skipping():
            return
        if self.buf_line is None and data.strip():
            lead = data[: len(data) - len(data.lstrip())]
            self.buf_line = self.getpos()[0] + lead.count("\n")
        self.buf.append(data)

    # ---------- 요소 ----------

    def handle_starttag(self, tag, attrs):
        if tag in BLOCK_TAGS:
            self._flush()
        attrs = dict(attrs)
        classes = set((attrs.get("class") or "").split())
        line = self.getpos()[0]

        if self._in_scope():
            self._check_anywhere(tag, attrs, line)
            if not self._skipping():
                self._check_element(tag, attrs, classes, line)

        if tag in VOID_TAGS:
            return
        if self.stack:
            self.stack[-1]["children"].append((tag, classes))
        self.stack.append({
            "tag": tag,
            "skip": tag in SKIP_TAGS or bool(classes & SKIP_CLASSES),
            "children": [],
            "id": attrs.get("id"),
            "line": line,
            "scoped": self._in_scope(),
        })

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in BLOCK_TAGS:
            self._flush()
        if not any(e["tag"] == tag for e in self.stack):
            return
        while self.stack:
            e = self.stack.pop()
            if e["tag"] == tag:
                break
        if tag == "section" and e["scoped"]:
            self._check_section(e)

    def close(self):
        super().close()
        self._flush()
        # 닫히지 않은 섹션
        for e in reversed(self.stack):
            if e["tag"] == "section" and e["scoped"]:
                self._check_section(e)

    # ---------- 구조 ----------

    # 코드·SVG 안에서도 검사
    def _check_anywhere(self, tag, attrs, line):
        if tag == "style":
            self._report(line, "<style> 사용. 스타일은 템플릿 것만 씀")
        sid = attrs.get("id")
        if sid and sid in self.ids:
            self._report(line, f"id 중복: {sid}. 목차 링크·실습 요소가 엉뚱한 곳을 가리킴")
        if sid:
            self.ids.add(sid)

    def _check_element(self, tag, attrs, classes, line):
        if tag == "section" and not attrs.get("id"):
            self._report(line, "section에 id 없음. 목차 링크에 필요")
        if tag == "section" and any(e["tag"] == "section" for e in self.stack):
            self._report(line, "section 중첩. 앞 섹션을 </section>으로 닫을 것")
        if tag == "main":
            self._report(line, "<main> 사용. 템플릿이 붙이므로 쓰지 않음")
        if tag == "p" and "sub" not in classes:
            self._report(line, "<p> 문단 사용. 목록·표로 바꿀 것")

    def _check_section(self, e):
        kids = e["children"]
        has_key = len(kids) >= 2 and kids[0][0] == "h2" and "key" in kids[1][1]
        if not has_key:
            name = e["id"] or "(id 없음)"
            self._report(e["line"], f"섹션 '{name}'에 h2 바로 다음 핵심 박스(div.key) 없음")


def check(html, scoped=None):
    """위반 목록을 (행 번호, 내용) 튜플로 반환

    scoped: True면 <main> 안만 검사. None이면 <main>이 있을 때 True
    """
    if scoped is None:
        scoped = "<main" in html
    parser = _Checker(scoped)
    parser.feed(html)
    parser.close()
    return sorted(parser.violations, key=lambda v: v[0] or 0)


def format_violations(violations):
    return [f"{line}행: {msg}" for line, msg in violations]


def main(argv):
    if len(argv) != 2:
        print("사용: python3 lint.py <html 파일>", file=sys.stderr)
        return 2
    violations = check(Path(argv[1]).read_text(encoding="utf-8"))
    if not violations:
        print("위반 없음")
        return 0
    print("\n".join(format_violations(violations)))
    print(f"위반 {len(violations)}건")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
