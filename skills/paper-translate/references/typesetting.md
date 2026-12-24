# 조판

## 방식을 고른다

`pdfinfo`의 Producer와 `pdffonts`의 글꼴 이름을 보고 고른다.

| 원본 | 방식 |
|---|---|
| TeX로 만든 PDF (pdfTeX, Computer Modern, Type 1 글꼴) | LaTeX로 다시 조판 |
| 스캔본, 워드프로세서나 출판사 조판 | HTML로 조판해 Chrome으로 인쇄 |

LaTeX로 판면을 재현하기 어려운 원본(복잡한 다단, 특수한 양식)은 HTML을 쓴다.

## 원본을 잰다

쪽 크기, 본문 네 변의 위치, 단 너비와 간격, 본문·제목·초록·각주의 글자 크기, 줄 간격, 들여쓰기, 머리말과 쪽 번호의 위치, 쪽마다 처음과 끝에 오는 문장을 적는다. 스캔본은 쪽마다 크기가 다르므로 그 범위 안의 한 크기로 통일한다. 가로로 놓인 쪽이 섞여 있으면 방향이 같은 쪽끼리 통일한다.

## 글꼴

| 항목 | 기본값 |
|---|---|
| 한글 본문 | KoPubWorld 바탕. 원본 글자가 가늘면(Computer Modern) Light, 진하면(Times, Century, 스캔본) Medium |
| 한글 제목 | KoPubWorld 바탕 Bold. 원본 제목이 산세리프면 KoPubWorld 돋움 Bold(HTML은 `class="sans"`) |
| 한글 크기 | LaTeX는 영문의 0.92배. HTML은 영문과 한글이 모두 원본 본문 크기(2단 논문은 9pt 안팎) |
| 줄 간격 | 한글 크기의 1.4~1.5배를 목표로 한다. 쪽을 채우려고 틀이 자동으로 조절하며, HTML은 1.35~1.65배 안에서 움직인다 |
| 영문과 수식 | LaTeX는 Latin Modern. HTML은 영문은 KoPubWorld 바탕, 수식은 STIX Two Text |

## 쪽을 맞춘다

원본의 쪽이 끝나는 문장을 찾아 번역문의 같은 자리에서 쪽을 넘긴다. 줄 간격은 두 틀이 쪽에 맞게 자동으로 조절한다.

- 쪽이 넘치면 글자 크기를 줄이고, 줄 사이가 눈에 띄게 벌어지면 키운다. LaTeX는 `\hangulscale`을 0.01~0.02씩 바꾼다. HTML은 틀이 자동으로 줄이므로 키울 때만 `--size`를 바꾼다
- 본문 글자 크기는 문서 전체에서 하나로 쓴다

## LaTeX

원본의 문서 클래스와 판면을 맞춘 뒤 `korean.tex`를 `\input` 한다.

```latex
\documentclass[12pt,a4paper]{article}
\setlength{\textwidth}{6in}  % 원본에서 잰 값
\newcommand{\hangulscale}{0.92}
\input{korean}
\begin{document}
... 앞 쪽의 마지막 문장 \srcpage 다음 쪽의 첫 문장 ...
```

- 조판: `tectonic --keep-logs 원고.tex`. 로그의 `Overfull`은 모두 고친다
- `\srcpage`는 문단 안에서는 그 줄의 끝에서 쪽을 넘긴다. 별행 수식 바로 뒤에서 쪽이 넘어가면 `\par\srcpage\noindent`로 쓴다
- 2단 원본은 단이 끝나는 자리마다 `\srcpage`를 넣는다
- `\mbox`로 낱말을 묶지 마라. 줄이 넘친다
- 원본의 번호 형식(`\thesection`, 수식 번호)과 목록 모양을 맞춘다
- 로그에 `조사 줄바꿈 방지 설정 실패`가 있으면 조판은 되지만 조사가 줄 앞에 떨어질 수 있으니 쪽별 비교에서 확인한다

## HTML

`pages.html`의 `:root`와 `@page`를 원본에서 잰 값으로 바꾸고, `<!-- 쪽 -->` 자리에 원본 쪽마다 `<section class="page">` 하나를 넣는다.

```html
<section class="page">
  <div class="head"><b>646</b><span>학술지 머리말</span></div>
  <div class="body">
    <p class="cont">앞 쪽에서 이어진 문단...</p>
    <p class="cut">다음 쪽으로 이어지는 문단...</p>
  </div>
</section>
```

```bash
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu \
  --no-pdf-header-footer --virtual-time-budget=10000 --print-to-pdf=결과.pdf "file://<작업 폴더>/원고.html"
```

- 2단은 `--columns: 2`로 한다. 단 나눔은 자동이다. 원본에서 그림이 단의 맨 위에 있으면 그 `figure`에 `break-before: column`을 준다
- 글자 크기는 `--size`를 상한으로 모든 쪽이 들어갈 때까지 자동으로 줄인다. 그래도 안 되면 PDF에 `넘침: N쪽`만 나온다. 그 쪽의 경계와 본문 영역을 다시 확인한다
- 제목, 저자, 첫 쪽 각주는 `position: absolute`로 원본 위치에 놓고, 그 쪽 `.body`의 `top`과 `height`는 원본에서 잰 본문 시작 위치와 높이로 따로 정한다
- 영어 병기는 `<span class="en" lang="en">`으로 감싼다. 긴 병기가 줄 끝에서 나뉘어 낱말 사이가 벌어지지 않는다
- 분수나 합 기호가 있는 수식은 MathML로 쓴다

## 그림

원본에서 그림만 자른다. 설명은 빼고 잘라 번역문으로 따로 조판한다.

- LaTeX: 원본 PDF에서 바로 넣는다. 벡터 그림이 그대로 유지된다. 좌표는 쪽의 왼쪽 아래가 기준이다

  ```latex
  \includegraphics[page=4,viewport=318 48 600 164,clip,width=\linewidth]{원본.pdf}
  ```
- HTML: `pymupdf`의 `page.get_pixmap(clip=영역, dpi=300)`으로 자른다. 벡터 그림은 600dpi로 한다. 좌표는 쪽의 왼쪽 위가 기준이다
- 자른 이미지를 열어 위아래 본문 글자가 딸려 오지 않았는지 확인한다
