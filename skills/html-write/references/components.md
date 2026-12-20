# 구성 요소

여기 있는 요소와 클래스만 써라. 클래스는 템플릿 CSS에 정의된 것이다. `<style>`, `<link>`를 쓰지 말고, 인라인 `style`로 색·글꼴을 지정하지 마라. 인라인 `style`은 실습의 배치(`flex: 1`, `width`)에만 쓴다.

본문의 `<`는 `&lt;`, `&`는 `&amp;`로 써라. 코드·Mermaid·수식 안에서도 같다.

## 머리

```html
<header>
  <h1>블록 암호 운영 모드</h1>
  <p class="sub">Block Cipher Modes of Operation · ECB, CBC, CTR</p>
</header>
```

- `h1`: 문서 제목. 브라우저 탭 제목과 목차 맨 위에 그대로 쓰임
- `p.sub`: 영문 이름과 다루는 범위 한 줄. 문서에서 허용되는 `<p>`는 이것뿐

## 섹션

```html
<section id="cbc">
  <h2>CBC <span class="en">Cipher Block Chaining</span></h2>
  <div class="key"><ul>
    <li>평문 블록을 직전 암호문 블록과 XOR한 뒤 암호화</li>
    <li>같은 평문 블록이라도 앞 내용이 다르면 다른 암호문</li>
  </ul></div>
  <h3>복호화가 맞는 이유</h3>
  <ul>
    <li>…</li>
  </ul>
</section>
```

- `id`: 영문 소문자 kebab-case. 목차 링크와 문서 안 링크(`<a href="#cbc">`)에 씀
- `h2` 바로 다음에 `div.key`가 와야 함 (검사 대상)
- 번호(`01`, `1.1`)는 템플릿이 붙임. 제목에 번호를 쓰지 마라
- `h3`는 `section` 바로 아래에 둬야 번호가 붙음. `h4`는 번호 없는 소제목
- `section` 안에 `section`을 넣지 마라

## 예시 박스

```html
<div class="ex"><div class="ex-t">예시: x = 1000, y = 5000</div>
  <ul><li>…</li></ul>
</div>
```

## 계산 과정

단계별 계산, 비트 연산, 메시지 흐름처럼 공백 정렬이 필요한 기록에 쓴다.

```html
<pre class="eq">C<sub>1</sub> = E<sub>K</sub>(P<sub>1</sub> ⊕ IV)
C<sub>2</sub> = E<sub>K</sub>(P<sub>2</sub> ⊕ C<sub>1</sub>)    ← 직전 암호문 사용</pre>
```

- `<sub>` `<sup>`를 쓸 수 있음
- 줄 끝 설명은 `←` 뒤에 짧게

## 수식

- 인라인: `\( ack = seq + 1 \)`, 블록: `\[ seq_{next} = (seq + len) \bmod 2^{32} \]`
- 식 하나를 보여 줄 때 씀. 여러 줄 계산은 `pre.eq`
- 수식 바로 아래에 기호의 뜻을 목록으로 적어라

## 표

```html
<table>
  <thead><tr><th>모드</th><th>병렬 암호화</th><th>패딩</th></tr></thead>
  <tbody><tr><td>CBC</td><td>불가</td><td>필요</td></tr></tbody>
</table>
```

- 가로 스크롤은 템플릿이 처리함
- 숫자 셀에는 `class="mono"`

## 코드

```html
<pre><code class="language-python">s = socket.create_connection(("example.com", 80))</code></pre>
```

- 언어 클래스를 지정하라: `language-python`, `language-bash`, `language-js` 등
- 짧은 이름·값은 인라인 `<code>`

## 그림: Mermaid

흐름도, 시퀀스, 상태 전이, 클래스 관계, ER에 쓴다.

```html
<figure>
<pre class="mermaid">sequenceDiagram
  participant C as 클라이언트
  participant S as 서버
  C->>S: SYN, seq=x
  S->>C: SYN-ACK, seq=y, ack=x+1
</pre>
  <figcaption>세그먼트 교환 순서</figcaption>
</figure>
```

- 종류: `flowchart`, `sequenceDiagram`, `stateDiagram-v2`, `classDiagram`, `erDiagram`
- 노드는 15개 이하. 넘으면 그림을 나눠라
- 라벨에 괄호·쉼표가 있으면 따옴표로 감싸라: `A["요청(HTTP)"]`
- `style`, `classDef`, `%%{init}%%`로 색을 지정하지 마라. 템플릿이 테마에 맞춰 칠함

## 그림: SVG

Mermaid로 그릴 수 없는 그림에만 쓴다: 패킷·메모리 레이아웃, 블록 구조, 행렬, 좌표 그림.

```html
<figure>
  <svg viewBox="0 0 800 120" role="img" aria-label="헤더 필드 중 순서 번호와 확인 응답 번호">
    <g font-size="13">
      <rect class="bx" x="100" y="20" width="190" height="40" rx="5"/>
      <rect class="bx acc" x="305" y="20" width="190" height="40" rx="5"/>
      <text x="195" y="45" text-anchor="middle">포트 번호</text>
      <text x="400" y="45" text-anchor="middle">순서 번호</text>
      <line class="ln acc" x1="400" y1="60" x2="400" y2="92" marker-end="url(#arrow-acc)"/>
      <text class="mu" x="410" y="104" font-size="12">32비트</text>
    </g>
  </svg>
  <figcaption>헤더 필드 일부</figcaption>
</figure>
```

- `viewBox` 너비는 800으로 잡아라. 본문 폭과 같아 좌표 1이 1px
- 글자 크기는 `font-size` 속성으로 12~14
- 색은 클래스로만 칠하라. `fill`·`stroke` 속성에 색 값을 쓰지 마라. 다크 모드에서 바뀌지 않는다

| 클래스 | 용도 |
|---|---|
| `.bx` `.bx.sub` | 상자 (바탕색, 회색) |
| `.bx.acc` `.bx.hot` | 파랑·주황 강조 상자 |
| `.ln` `.ln.acc` `.ln.hot` | 선 |
| `text.m` `text.mu` | 고정폭 글자, 흐린 글자 |
| `text.acc` `text.hot` | 파랑·주황 글자 |

- 화살표는 템플릿의 마커를 써라: `marker-end="url(#arrow)"`, `url(#arrow-acc)`, `url(#arrow-hot)`. 마커를 새로 정의하지 마라
- 다 그린 뒤 상자마다 글자 폭이 상자 폭보다 작은지, 선이 글자를 지나지 않는지 좌표로 다시 계산하라

## 실습

값을 바꿔 결과를 봐야 이해되는 곳에만 쓴다.

```html
<div class="lab">
  <div class="lab-title">직접 해 보기: 확인 응답 번호</div>
  <div class="row">
    <div class="field"><label for="ack-seq">순서 번호</label><input id="ack-seq" type="number" value="1000"></div>
    <button class="btn" id="ack-run" type="button">계산</button>
  </div>
  <div class="out" id="ack-out"></div>
</div>
<script>
(() => {
  const run = () => {
    const seq = Number(document.getElementById('ack-seq').value);
    document.getElementById('ack-out').textContent = `ack = ${(seq + 1) % 2 ** 32}`;
  };
  document.getElementById('ack-run').addEventListener('click', run);
  run();
})();
</script>
```

- 스크립트는 실습 바로 뒤, 같은 섹션 안에 두고 즉시 실행 함수로 감싸라. 전역 변수를 만들지 마라
- `id`에는 실습마다 다른 접두어를 붙여라 (`ack-`)
- 외부 라이브러리를 쓰지 마라
- 처음 열었을 때 기본값으로 한 번 계산해 결과가 보이게 하라
- 버튼 `.btn`, 보조 버튼 `.btn.ghost`, 결과 `.out`

## 글자 강조

| 클래스 | 용도 |
|---|---|
| `.acc` | 파랑: 입력·선택·기준값 |
| `.hot` | 주황: 바뀐 값·주의할 점 |
| `.muted` `.small` | 흐린 글자, 작은 글자 |
| `.mono` | 고정폭 숫자·값 |
