#!/usr/bin/env python3
"""외부에서 포크한 스킬에 업스트림 변경을 3-way로 병합한다.

  skills/<name>/    포크 (고친 사본)
  upstream/<name>/  포크한 시점의 업스트림 원본 (기준본)
  --source          지금의 업스트림 원본

--check   바뀐 파일만 알린다. 종료 코드 0 = 그대로, 1 = 바뀜, 2 = 원본 없음
(없음)    병합하고 기준본을 새 원본으로 바꾼다. 충돌이 있으면 종료 코드 1
"""

import argparse
import filecmp
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
# 스킬별 업스트림 원본 위치
SOURCES = {
    # Anthropic 공식 저장소 클론. Claude Code가 마켓플레이스로 받아 갱신한다
    "docx": "~/.claude/plugins/marketplaces/anthropic-agent-skills/skills/docx",
}
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store")


def files(root: Path) -> set[str]:
    ignored = {"__pycache__", ".DS_Store"}
    return {
        str(p.relative_to(root)) for p in root.rglob("*")
        if p.is_file() and p.suffix != ".pyc" and not ignored & set(p.relative_to(root).parts)
    }


def same(a: Path, b: Path) -> bool:
    return a.exists() and b.exists() and filecmp.cmp(a, b, shallow=False)


def changed(base: Path, src: Path) -> list[str]:
    return sorted(p for p in files(base) | files(src) if not same(base / p, src / p))


def merge(rel: str, base: Path, src: Path, fork: Path) -> str | None:
    """파일 하나를 병합하고 결과를 한 줄로 돌려준다. 할 일이 없으면 None"""
    b, u, f = base / rel, src / rel, fork / rel
    if not b.exists():  # 업스트림에 새로 생김
        if not f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(u, f)
            return f"추가   {rel}"
        return None if same(f, u) else f"충돌   {rel} (포크와 업스트림이 같은 이름의 새 파일을 만듦)"
    if not u.exists():  # 업스트림에서 지워짐
        if not f.exists():
            return None
        if same(f, b):
            f.unlink()
            return f"삭제   {rel}"
        return f"충돌   {rel} (포크에서 고친 파일을 업스트림이 지움. 포크 쪽을 남김)"
    if not f.exists():
        return f"건너뜀 {rel} (포크에서 지운 파일)"
    if same(f, b):
        shutil.copy2(u, f)
        return f"갱신   {rel}"
    if same(f, u):
        return None
    r = subprocess.run(
        ["git", "merge-file", "-L", "포크", "-L", "기준본", "-L", "업스트림", str(f), str(b), str(u)],
        capture_output=True, text=True,
    )
    if r.returncode == 0:
        return f"병합   {rel}"
    if r.returncode > 0:
        return f"충돌   {rel} ({r.returncode}곳, 충돌 표시를 풀 것)"
    return f"충돌   {rel} (병합 실패: {r.stderr.strip()}. 포크 쪽을 남김)"


def main() -> int:
    p = argparse.ArgumentParser(description="포크한 스킬에 업스트림 변경을 병합한다")
    p.add_argument("skill")
    p.add_argument("--check", action="store_true", help="바뀐 파일만 알린다")
    p.add_argument("--source", help="업스트림 원본 폴더 (기본: 스크립트에 적힌 위치)")
    a = p.parse_args()

    base, fork = REPO / "upstream" / a.skill, REPO / "skills" / a.skill
    if not base.is_dir():
        print(f"{a.skill}: 기준본 upstream/{a.skill}/이 없다. 포크한 스킬이 아니다", file=sys.stderr)
        return 2
    src = Path(a.source or SOURCES.get(a.skill, "")).expanduser()
    if not (a.source or a.skill in SOURCES) or not src.is_dir():
        print(f"{a.skill}: 업스트림 원본이 없다 ({src})", file=sys.stderr)
        return 2

    diff = changed(base, src)
    if a.check:
        for rel in diff:
            print(rel)
        return 1 if diff else 0

    conflict = False
    for rel in diff:
        line = merge(rel, base, src, fork)
        if line:
            print(line)
            conflict |= line.startswith("충돌")
    shutil.rmtree(base)
    shutil.copytree(src, base, ignore=IGNORE)
    if not diff:
        print("바뀐 것 없음")
    return 1 if conflict else 0


if __name__ == "__main__":
    sys.exit(main())
