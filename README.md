# skills

Claude Code·Codex·Antigravity가 같은 파일로 함께 쓰는 개인용 에이전트 스킬 세트.

## 설치

```bash
./scripts/link.sh
```

스킬과 전역 지침을 Claude Code·Codex·Antigravity에 링크한다. 원본이 없어진 이 레포의 링크는 함께 정리한다. `--check`를 붙이면 아무것도 바꾸지 않고 현재 상태만 검증한다.

```bash
./scripts/check-skills.sh
```

스킬이 [작성 규약](./AGENTS.md)을 지키는지 검사한다. frontmatter 필드, 본문 단어 수, `@` 임포트, 참조 파일 존재 여부, README 등재를 본다. 스킬을 추가하거나 고친 뒤 돌린다.

```bash
./scripts/sync-upstream.py docx
```

외부에서 포크한 스킬에 업스트림 변경을 3-way로 병합한다. 포크한 시점의 원본은 `upstream/<name>/`에 있다. `--check`를 붙이면 바뀐 파일만 보여 준다. 업스트림이 바뀌면 `check-skills.sh`가 WARN으로 알린다.

| 원본 | Claude Code | Codex | Antigravity |
|---|---|---|---|
| `skills/<name>/` | `~/.claude/skills/<name>` | `~/.codex/skills/<name>` | `~/.gemini/config/skills/<name>` |
| `global-instructions.md` | `~/.claude/CLAUDE.md` | `~/.codex/AGENTS.md` | `~/.gemini/AGENTS.md` |

스킬 본문과 전역 지침 모두 하네스 중립으로 쓰므로 한 파일을 세 에이전트가 공유한다.

## 스킬

### 프리미티브 — 다른 스킬이 재사용

| 스킬 | 역할 |
|---|---|
| `deep-interview` | frontier 기반 라운드 인터뷰로 요구사항 확정 |
| `delegation` | 서브에이전트 위임 여부·병렬 수·모델 티어를 추천안과 함께 확인. 리뷰는 다른 벤더 CLI(codex·claude·agy)도 선택지로 두고, 모델 계열·추론 수준은 CLI에서 조회한 목록으로 물음 |
| `spec-review` | 문서를 완결성·실행가능성 두 축으로 리뷰 |
| `code-review` | 코드를 정확성·정합성 두 축으로 리뷰 |

### 문서

| 스킬 | 역할 |
|---|---|
| `design` | 규모(S/M/L) 판정 → 인터뷰 → M이면 `docs/design/`, L이면 prd·trd로 |
| `prd` | 무엇을 왜 만드는지 → `docs/prd/` |
| `trd` | 어떻게 만드는지 → `docs/trd/` |

### 개발

| 스킬 | 역할 |
|---|---|
| `implement` | 확정 문서를 열어 읽고 요구사항 ID 단위로 구현. 끝나면 대조 |
| `tdd` | RED-GREEN-REFACTOR |
| `root-cause` | 재현 → 가설 → 반증 → 왜 세 번 |
| `frontend-design` | 다이얼 3개로 방향 확정 후 구조가 다른 변형 2~3개 제시. AI 티 패턴과 마감 체크리스트 포함 |

### Git

| 스킬 | 역할 |
|---|---|
| `branch-flow` | 브랜치 생성 → 커밋 → 셀프 리뷰 → PR 작성 |
| `post-merge` | 머지 후 로컬 정리 |

### Office 문서

| 스킬 | 역할 |
|---|---|
| `lab-pptx` | 발표 자료(pptx)를 학술 발표 형식으로 새로 작성. 쪽 구성·글머리기호·약어·캡션·문체·그림 규칙을 담고, `pptx-edit`도 이 규칙을 따른다. 규칙 검사 `scripts/check_deck.py`, 한글·영문 글꼴 나누기 `scripts/split_fonts.py`, 단계별 나타내기 `scripts/add_steps.py` 포함 |
| `pptx-edit` | 열어 둔 발표 파일(pptx)을 복사본에서 고친 뒤 바뀐 슬라이드만 원래 파일에 병합. 병합 스크립트 `scripts/merge_slides.py` 포함 |
| `docx-edit` | 닫힌 Word 문서(docx)를 백업한 뒤 고쳐 원래 파일에 저장. 백업 후 원래 파일이 바뀌었으면 덮어쓰지 않음 |
| `docx` | Word 문서 생성·읽기·변경 추적·댓글. Anthropic `docx` 스킬의 포크로 영어 원문 유지. A4·맑은 고딕 기본, 댓글 작성자는 git 사용자 이름 |

### HTML 문서

| 스킬 | 역할 |
|---|---|
| `html-write` | 학습 자료·정리본·보고서를 개조식 HTML 파일로 작성. 고정 템플릿(접이식 목차, 라이트/다크 토글, Mermaid·KaTeX·구문 강조)에 본문만 끼우고, 조립 스크립트가 서술형 종결과 섹션 구조를 검사 |

### 논문

| 스킬 | 역할 |
|---|---|
| `paper-translate` | 논문 PDF를 원본과 쪽 단위로 맞는 한국어 PDF로 번역. 용어집을 논문마다 이어서 쓴다. 조판 틀 `scripts/korean.tex`(LaTeX)·`scripts/pages.html`(HTML), 원본과 비교하는 `scripts/check_translation.py` 포함 |

### 프로젝트 설정

| 스킬 | 역할 |
|---|---|
| `init` | 프로젝트 지침 파일 작성 + `AGENTS.md` ← `CLAUDE.md` 연결. Claude Code에서는 번들 `/init`를 대체한다 |

### 메타 — 이 저장소 전용

| 스킬 | 역할 |
|---|---|
| `skill-writer` | 스킬화 가치 판정 → 작성 → 검증(규약 검사·본문 리뷰·발동 테스트). 수정·분할·삭제도 담당 |

## 흐름

```
design ─┬─ (S) 문서 없이 ───────────┐
        ├─ (M) 설계 메모 ───────────┤
        └─ (L) prd → trd ──────────┤
                                   ↓
                              implement ── tdd / frontend-design / root-cause
                                   ↓
                 branch-flow (커밋 → code-review → PR) → post-merge
```

`implement`가 문서와 코드를 잇는다. 확정된 문서를 실제로 열어 읽는 것으로 시작하고, 요구사항 ID 하나가 작업 단위다.

`deep-interview`와 `spec-review`는 design·prd·trd가, `code-review`는 branch-flow가, `delegation`은 조사가 필요한 모든 스킬이 부른다.

발표 자료는 `lab-pptx`(새로 만들기)와 `pptx-edit`(고치기)이 맡는다. `pptx-edit`은 글과 그림의 규칙을 `lab-pptx`에서 가져오고, 두 스킬 모두 파일 처리는 설치된 pptx 범용 스킬에 맡긴다.

논문 번역은 `paper-translate`가 맡고, 원문 대조는 `delegation`으로 위임한다.

`skill-writer`는 이 흐름 밖에 있다. 스킬을 만들거나 고치는 작업에서 `design`을 대신하고, `deep-interview`(요구가 얇을 때), `delegation`(리뷰·발동 테스트 위임), `branch-flow`(브랜치·커밋·PR)를 부른다. 본문 리뷰는 `spec-review`의 규율만 따르고 프롬프트는 스킬 본문용으로 바꿔 쓴다 — 기존 두 축은 설계 문서를 전제하기 때문이다.

설계 메모는 M에서만 쓴다. L은 PRD·TRD가 그 역할을 대신하므로 같은 내용을 세 번 적지 않는다.

## 호출 방법

전부 자동 발동한다(`disable-model-invocation`을 쓰지 않는다). 세 하네스 모두 frontmatter의 `name`과 `description`만 읽고, description이 발동 조건이 된다. 이름으로 직접 부를 수도 있으며 부르는 형식은 하네스마다 다르다(예: Claude Code의 `/design`).

Claude Code에서는 `init`이 번들 스킬 `/init`와 이름이 같아 **그것을 덮어쓴다.** 개인 스킬이 번들 스킬보다 우선한다.

Claude Code의 claude.ai 동기화 스킬 `anthropic-skills:docx`는 이름 공간이 달라 `docx`와 함께 목록에 오른다. 설정의 `skillOverrides`에서 `"anthropic-skills:docx": "off"`로 꺼 둔다.

## 설계 원칙

작성 규약은 [AGENTS.md](./AGENTS.md) 참고.

경량성은 스킬 개수가 아니라 **로드 시점**으로 확보한다. 상시 비용은 description뿐이고 본문은 발동할 때만 들어온다. 그래서 스킬은 많아도 되고, 필요하면 절차가 복잡해도 된다 — 대신 `SKILL.md`는 1000단어를 넘기지 않고 넘치는 것은 `references/`로 뺀다. 작업 종류에 따라 읽을 참조 파일이 갈리는 라우팅 스킬만 예외를 받는다(현재 `frontend-design` 하나).

## 출처

`docx`는 [anthropics/skills](https://github.com/anthropics/skills)의 `skills/docx`(Apache 2.0)를 포크했다. 원문을 유지하고 하네스 전용 문구와 미국 기준 기본값만 고쳤다. 라이선스는 `skills/docx/LICENSE.txt`에 있다.

`frontend-design`의 디자인 규칙 일부는 [Leonxlnx/taste-skill](https://github.com/Leonxlnx/taste-skill) (MIT)에서 가져와 한국어로 재작성하고 이 저장소 범위에 맞게 압축했다.
