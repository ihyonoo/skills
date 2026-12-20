#!/usr/bin/env python3
"""본문 조각을 html-write 템플릿에 끼워 문서 파일을 만든다.

사용: python3 build.py <본문 조각 파일> <출력 경로>
- 조각을 lint.py 규칙으로 먼저 검사. 위반이 있으면 파일을 쓰지 않고 종료 코드 1
- 출력 경로에 파일이 있으면 덮어쓰지 않고 -2, -3 …을 붙임
- 성공하면 실제로 쓴 경로 한 줄을 출력
"""
import html
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from lint import check, format_violations  # noqa: E402

TEMPLATE = HERE / "template.html"
H1 = re.compile(r"<h1[^>]*>(.*?)</h1>", re.S)
TAG = re.compile(r"<[^>]+>")
BR = re.compile(r"<br\s*/?>", re.I)
SLOT = re.compile(r"\{\{(TITLE|BODY)\}\}")
ID = re.compile(r'\sid="([^"]+)"')


def title_of(fragment):
    m = H1.search(fragment)
    if not m:
        return None
    text = " ".join(html.unescape(TAG.sub("", BR.sub(" ", m.group(1)))).split())
    return html.escape(text, quote=False)


def free_path(path):
    if not path.exists():
        return path
    n = 2
    while True:
        candidate = path.with_name(f"{path.stem}-{n}{path.suffix}")
        if not candidate.exists():
            return candidate
        n += 1


def main(argv):
    if len(argv) != 3:
        print("사용: python3 build.py <본문 조각 파일> <출력 경로>", file=sys.stderr)
        return 2
    fragment = Path(argv[1]).read_text(encoding="utf-8")
    target = Path(os.path.abspath(os.path.expanduser(argv[2])))
    if target.suffix.lower() != ".html":
        print(f"출력 경로는 .html 파일이어야 함: {target}")
        return 1

    title = title_of(fragment)
    if title is None:
        print("본문 조각에 <h1>이 없음. <header><h1>문서 제목</h1></header>로 시작할 것")
        return 1
    if not title:
        print("<h1>이 비어 있음. 문서 제목을 적을 것")
        return 1

    # 조각은 <main> 유무와 관계없이 전체를 검사. 템플릿 id와 겹쳐도 위반
    template = TEMPLATE.read_text(encoding="utf-8")
    violations = check(fragment, scoped=False, reserved=set(ID.findall(template)))
    if violations:
        print("\n".join(format_violations(violations)))
        print(f"위반 {len(violations)}건. 파일을 쓰지 않음")
        return 1

    # 한 번에 치환. 제목·본문 안의 {{...}}는 그대로 둠
    slots = {"TITLE": title, "BODY": fragment}
    doc = SLOT.sub(lambda m: slots[m.group(1)], template)
    out = free_path(target)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(doc, encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
