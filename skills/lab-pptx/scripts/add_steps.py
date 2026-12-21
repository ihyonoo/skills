#!/usr/bin/env python3
"""절차 그림의 도형을 클릭할 때마다 한 단계씩 나타나게 한다.

사용: python3 add_steps.py <pptx 파일> <쪽 번호> "도형이름,도형이름" "도형이름" ...
- 인자 하나가 클릭 한 번. 쉼표로 묶은 도형은 함께 나타남
- PowerPoint의 '나타내기' 효과를 씀
- 거부하면 파일을 바꾸지 않고 종료 코드 2
"""
import argparse
import sys
from itertools import count

from lxml import etree
from pptx import Presentation

NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
P = f"{{{NS}}}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
START = '<p:stCondLst><p:cond delay="0"/></p:stCondLst>'


def appear(ids, shape_id, node_type):
    return (
        f'<p:par><p:cTn id="{next(ids)}" presetID="1" presetClass="entr" presetSubtype="0" fill="hold" '
        f'nodeType="{node_type}">{START}<p:childTnLst><p:set><p:cBhvr>'
        f'<p:cTn id="{next(ids)}" dur="1" fill="hold">{START}</p:cTn>'
        f'<p:tgtEl><p:spTgt spid="{shape_id}"/></p:tgtEl>'
        '<p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst></p:cBhvr>'
        '<p:to><p:strVal val="visible"/></p:to></p:set></p:childTnLst></p:cTn></p:par>'
    )


def timing(steps):
    """steps: 클릭마다 나타날 도형 id 목록"""
    ids = count(1)
    root, sequence = next(ids), next(ids)
    clicks = ""
    for step in steps:
        outer, inner = next(ids), next(ids)
        effects = "".join(appear(ids, s, "withEffect" if i else "clickEffect") for i, s in enumerate(step))
        clicks += (
            f'<p:par><p:cTn id="{outer}" fill="hold"><p:stCondLst><p:cond delay="indefinite"/></p:stCondLst>'
            f'<p:childTnLst><p:par><p:cTn id="{inner}" fill="hold">{START}'
            f'<p:childTnLst>{effects}</p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn></p:par>'
        )
    return etree.fromstring(
        f'<p:timing xmlns:p="{NS}"><p:tnLst><p:par>'
        f'<p:cTn id="{root}" dur="indefinite" restart="never" nodeType="tmRoot"><p:childTnLst>'
        '<p:seq concurrent="1" nextAc="seek">'
        f'<p:cTn id="{sequence}" dur="indefinite" nodeType="mainSeq"><p:childTnLst>{clicks}</p:childTnLst></p:cTn>'
        '<p:prevCondLst><p:cond evt="onPrev" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:prevCondLst>'
        '<p:nextCondLst><p:cond evt="onNext" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:nextCondLst>'
        '</p:seq></p:childTnLst></p:cTn></p:par></p:tnLst></p:timing>'
    )


def shape_names(slide):
    """맨 바깥 도형의 (이름, id). 수식이 든 도형은 mc:AlternateContent 안에 있어 python-pptx가 찾지 못한다"""
    for child in slide.shapes._spTree:
        if child.tag == f"{MC}AlternateContent":
            # PowerPoint처럼 첫 번째 Choice만 본다
            choice = child.find(f"{MC}Choice")
            elements = list(choice) if choice is not None else []
        else:
            elements = [child]
        for element in elements:
            properties = element.find(f"*/{P}cNvPr")
            if properties is not None:
                yield properties.get("name"), properties.get("id")


def find_shapes(slide, steps):
    """도형 이름을 id로 바꾼다. 잘못된 이름이면 ValueError"""
    found, used = {}, set()
    for name, shape_id in shape_names(slide):
        found.setdefault(name, []).append(shape_id)
    result = []
    for step in steps:
        ids = []
        for name in (n.strip() for n in step.split(",")):
            if name not in found:
                raise ValueError(f"도형이 없음: {name}")
            if len(found[name]) > 1:
                raise ValueError(f"이름이 같은 도형이 둘 이상: {name}")
            if name in used:
                raise ValueError(f"두 번 지정함: {name}")
            used.add(name)
            ids += found[name]
        result.append(ids)
    return result


def add_steps(path, page, steps):
    prs = Presentation(path)
    if not 1 <= page <= len(prs.slides):
        raise ValueError(f"없는 쪽: {page}")
    slide = prs.slides[page - 1]
    sld = slide._element
    if sld.find(f"{P}timing") is not None:
        raise ValueError(f"{page}쪽에 이미 애니메이션이 있음")
    element = timing(find_shapes(slide, steps))
    # 스키마 순서: ..., transition, timing, extLst
    ext = sld.find(f"{P}extLst")
    if ext is not None:
        ext.addprevious(element)
    else:
        sld.append(element)
    prs.save(path)


def main():
    parser = argparse.ArgumentParser(description="절차 그림에 클릭 단계 넣기")
    parser.add_argument("deck")
    parser.add_argument("page", type=int)
    parser.add_argument("steps", nargs="+")
    args = parser.parse_args()
    try:
        add_steps(args.deck, args.page, args.steps)
    except Exception as e:
        print(f"넣지 못함: {e}", file=sys.stderr)
        return 2
    print(f"{args.page}쪽: 클릭 {len(args.steps)}번")
    return 0


if __name__ == "__main__":
    sys.exit(main())
