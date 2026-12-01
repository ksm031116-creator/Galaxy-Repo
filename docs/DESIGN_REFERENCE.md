# Galaxy Repo 디자인 가이드 (DESIGN_REFERENCE)

작성일: 2026-11-30 / 대상: React + Vite + TypeScript + Tailwind CSS, 데스크톱 1280px 이상, 로컬 실행, 기본 언어 한국어, 기본 다크 테마.

이 문서만 보고 모든 화면을 만들 수 있게 쓴 문서입니다. 값이 "정해져 있다"고 쓴 곳은 개발자가 다시 고르지 않습니다.

---

## 1. 고른 레퍼런스 3가지와 인기 근거

원칙: 우리가 새로 발명한 디자인이 아니라, 이미 많이 쓰이고 평가가 좋은 것을 따른다. 로고, 브랜드 이름, 전용 에셋(아이콘, 글꼴 파일, 일러스트)은 복사하지 않는다. "방식"과 "규칙"만 빌린다.

### 1-1. UI 기준: shadcn/ui 컴포넌트 방식 + "Linear 스타일" 다크 도구 화면

- 컴포넌트 방식은 shadcn/ui를 쓴다. GitHub 별 129,488개, MIT 라이선스, 확인 시각 2026-11-30에도 커밋이 올라오는 중 (https://github.com/shadcn-ui/ui , GitHub API https://api.github.com/repos/shadcn-ui/ui 로 확인). shadcn/ui가 내부에서 쓰는 Radix 접근성 부품 `@radix-ui/react-dialog`는 최근 한 달(2026-10-31~11-29) npm 다운로드 약 3억 9,840만 회 (https://api.npmjs.org/downloads/point/last-month/@radix-ui/react-dialog). 명령 팔레트 부품 `cmdk`도 같은 기간 약 1억 9,945만 회 (https://api.npmjs.org/downloads/point/last-month/cmdk). 즉 "Tailwind + Radix + cmdk" 조합이 지금 웹 개발자 사이에서 가장 널리 검증된 조합이다.
- 겉모습(룩앤필)은 "Linear 스타일"을 따른다. 어두운 배경, 얇은 경계선, 조밀한 목록, 키보드 중심 조작, 보라-남색 계열 포인트 색 하나. 디자인 업계에서 "Linear 스타일/Linear 효과"라는 이름이 붙을 만큼 퍼진 흐름이다 (LogRocket: https://blog.logrocket.com/ux-design/linear-design , UX Collective: https://bootcamp.uxdesign.cc/the-rise-of-linear-style-design-origins-trends-and-techniques-4fd96aab7646 , 2026 SaaS 대시보드 트렌드: https://dev.to/thekitbase/saas-dashboard-design-trends-in-2026-with-examples-121m). 같은 검색에서 "너무 비슷해 보인다"는 비판도 있었다. 그래서 우리는 Linear 로고, 이름, 전용 그래픽, 전용 보라색 값을 그대로 쓰지 않고, 우리 토큰 값으로 새로 정의한다.
- 선택하지 않은 것과 이유:
  - Radix Themes: 별 8,889개, MIT (https://api.github.com/repos/radix-ui/themes), 마지막 푸시 2026-04-11. 완성형 테마라 좋지만 shadcn/ui보다 규모가 작고 Tailwind 변수 방식과 맞추기 번거롭다.
  - Vercel Geist: 글꼴(geist-font 별 3,800개, OFL-1.1, https://api.github.com/repos/vercel/geist-font)은 코드용 글꼴로만 빌린다. 디자인 시스템 자체는 오픈소스 컴포넌트 라이브러리가 아니라 채택하지 않는다.
  - Raycast, Arc, Notion, Obsidian: 사용자 수와 호평은 많지만(수치는 확인하지 못함) 웹에서 가져다 쓸 공개 컴포넌트 코드가 없다. 단, Raycast의 명령 팔레트 사용 습관과 Obsidian의 그래프 보기는 아래에서 개념만 참고한다.
  - 더 인기 있는 다른 대안(예: Material UI, Ant Design 등)은 이번 조사에서 별 수/다운로드를 비교하지 못했다. 이 부분은 미확인이다.

### 1-2. 은하 화면 기준: Google "100,000 Stars" + Obsidian 그래프 보기

- 주 레퍼런스는 Google Chrome Experiments의 "100,000 Stars" (https://stars.chromeexperiments.com/). 약 10만 개 별을 온도(색)로 구분해 3D로 보여주고, 별을 고르면 작은 정보 카드(위키백과 발췌)가 뜨고, 로딩 문구가 나오는 구성. 페이지가 Chrome Experiments에 올라와 있다는 점은 확인했으나 수상 이력이나 방문자 수치는 확인하지 못했다.
- 보조 참고는 Obsidian 그래프 보기 (https://obsidian.md , 웹 앱이 아니라 별 수 같은 공개 수치는 확인하지 못함). 노드 크기가 연결/중요도를 나타내고, 호버하면 이웃만 밝아지고 나머지는 흐려지는 규칙을 빌린다.
- GitHub 지구본과 수상작 three.js 은하 작품은 이번에 직접 확인하지 못했다. 근거로 쓰지 않는다.
- 구현 라이브러리: three.js 별 119,836개, MIT (https://api.github.com/repos/mrdoob/three.js). React에서 쓰기 위한 `@react-three/fiber`는 별 34,032개, MIT (https://api.github.com/repos/pmndrs/react-three-fiber).
- 무엇이 효과적인가(설계에 반영): (1) 순수한 검정 배경, (2) 별은 작은 점이고 색은 한 가지 의미만 가짐(온도 -> 우리는 카테고리), (3) 별을 고르면 화면은 그대로 두고 작은 카드만 뜸, (4) 크게 보이는 장식 대신 점의 밝기 차이로 깊이를 표현.

### 1-2-1. 카테고리로 확대해 들어가기(FR118): D3 "Zoomable Circle Packing" + "100,000 Stars"의 날아가기

- 2D 기준은 D3 공식 예제 "Zoomable Circle Packing"(https://observablehq.com/@d3/zoomable-circle-packing). D3는 별이 가장 많은 시각화 라이브러리 중 하나다(d3/d3, 별 약 11만 개로 알고 있으나 이번 작업에서 수치를 다시 확인하지는 못했다). 빌리는 것: 원을 누르면 그 원이 화면에 꽉 차게 부드럽게 확대되고, 원 바깥(빈 곳)을 누르면 한 단계 위로 올라간다. 확대된 단계의 바로 아래 원 이름만 보인다.
- 3D 기준은 위의 "100,000 Stars": 대상을 누르면 카메라가 그쪽으로 날아가 맞춘다. 우리는 카테고리 묶음을 감싸는 공(`center`, `radius`)이 화면에 꽉 차게 0.7초 동안 날아간다(움직임 줄이기면 바로 이동). 바깥 별은 지우지 않고 밝기 12%로 흐리게 남겨 지금 어디에 있는지 알 수 있게 한다.
- 길 표시(breadcrumb)는 shadcn/ui의 Breadcrumb 구성(`nav aria-label` + 순서 목록, 마지막 단계는 `aria-current="page"`, 구분자 `›`)을 따른다. 전체 구조와 Yggdrasil Diff가 같은 부품(`components/category-trail.tsx`)을 쓴다. `Esc`와 뒤로 가기는 한 단계 위.
- 들어간 단계의 범례는 그 카테고리의 바로 아래 카테고리들이고, 색은 팔레트 10색을 단계마다 다시 나눠 준다(색 + 모양 기호, 색만으로 구분하지 않는다). 그 카테고리에 바로 든 자료는 "바로 든 자료" 한 줄(흰 점, ◇)로 보인다.

### 1-3. 글꼴 체계: Pretendard + Geist Mono

- 한글/영문 본문: Pretendard. npm `pretendard` 최근 한 달 다운로드 약 280만 회 (https://api.npmjs.org/downloads/point/last-month/pretendard), GitHub 별 3,674개, 마지막 푸시 2026-07-23 (https://github.com/orioncactus/pretendard). 라이선스는 SIL Open Font License 1.1이다(GitHub API가 "기타"로만 표시해 README 기준으로 알고 있는 내용이며, 배포 전 저장소의 LICENSE 파일로 다시 확인할 것). 한국어 웹 서비스에서 가장 흔히 쓰이는 선택이라는 점은 별 수와 다운로드로 뒷받침되지만, 다른 한글 글꼴(Noto Sans KR, 나눔 등)과 직접 비교한 수치는 확인하지 못했다.
- 숫자/코드/파일 경로: Geist Mono (Vercel). 별 3,800개, OFL-1.1, 한 달 다운로드 약 1,681만 회 (`@fontsource-variable/geist-mono`, https://api.npmjs.org/downloads/point/last-month/@fontsource-variable/geist-mono). 대안인 JetBrains Mono(`@fontsource-variable/jetbrains-mono`)는 한 달 약 1,831만 회라 비슷하다. Geist 계열이 Vercel/shadcn 느낌과 맞아 Geist Mono로 정한다.

---

## 2. 우리가 빌리는 것 / 빌리지 않는 것

| 출처 | 빌리는 것 | 빌리지 않는 것 |
|---|---|---|
| shadcn/ui | 컴포넌트를 프로젝트 안으로 복사해서 직접 소유하는 방식(`components/ui/*`), Radix 접근성 부품, `cva`로 변형 정의, CSS 변수 테마 | shadcn 로고/문구, 기본 회색조 값(우리 토큰으로 대체) |
| Linear 스타일 | 어두운 층층 배경, 1px 경계선, 조밀한 행(높이 32~36px), 키보드 단축키, 명령 팔레트, 상태 점 아이콘 | Linear 로고, 이름, 전용 보라색 값, 마케팅 페이지의 그라데이션 연출 |
| Raycast | Cmd/Ctrl+K 하나로 모든 동작을 찾는 습관 | 아이콘, 로고 |
| 100,000 Stars | 검정 배경, 점 하나 = 항목 하나, 선택 시 작은 정보 카드 | Google 로고, 데이터, 코드 |
| Obsidian 그래프 | 호버 시 이웃 강조, 나머지 흐림 | 로고, 보라색 |

---

## 3. 디자인 토큰

`src/styles/tokens.css`에 그대로 붙여 넣는다. 다크가 기본(`:root`), 라이트는 `[data-theme="light"]`로 최소만 둔다. Tailwind 설정에서는 `bg-[hsl(var(--x))]`가 아니라 **색을 통째로 변수에 넣는 방식**(`--bg-0: #0a0a0f`)으로 두고, `tailwind.config.ts`의 `theme.extend.colors`에 `bg0: "var(--bg-0)"` 식으로 연결한다.

```css
:root {
  color-scheme: dark;

  /* 배경 층 (아래에서 위로 올라올수록 밝아짐) */
  --bg-0: #07070b;   /* 앱 바탕, 은하 화면 바탕 (은하 캔버스는 #000000 별도 사용) */
  --bg-1: #0d0d14;   /* 사이드바, 상단 바 */
  --bg-2: #14141d;   /* 카드, 패널 */
  --bg-3: #1b1b27;   /* 호버 행, 입력창 */
  --bg-4: #242434;   /* 눌림, 선택 행 */
  --overlay: rgb(0 0 0 / 0.6); /* 대화상자 뒤 */

  /* 경계선 */
  --border-subtle: rgb(255 255 255 / 0.06);
  --border: rgb(255 255 255 / 0.10);
  --border-strong: rgb(255 255 255 / 0.18);

  /* 글자 (배경 --bg-0 ~ --bg-3 위에서 대비 확인값) */
  --text-1: #ecedf4;   /* 제목, 본문 강조 (약 16:1) */
  --text-2: #b4b6c6;   /* 본문 (약 9:1) */
  --text-3: #8b8ea3;   /* 보조, 메타 (약 5.5:1) */
  --text-disabled: #5d6076; /* 비활성만. 의미 있는 정보에는 쓰지 않음 */
  --text-on-accent: #ffffff;

  /* 포인트 색: 하나만 */
  --accent: #6b74e8;          /* 버튼 배경, 선택 표시 (흰 글자와 약 4.6:1) */
  --accent-hover: #7b83f0;
  --accent-text: #a5abff;     /* 어두운 배경 위 링크/강조 글자 (약 8:1) */
  --accent-soft: rgb(107 116 232 / 0.16); /* 선택 배경 */
  --focus-ring: #a5abff;

  /* 의미 색 (글자용 / 배경용 쌍) */
  --success: #3ecf8e;  --success-soft: rgb(62 207 142 / 0.14);
  --warning: #f5b544;  --warning-soft: rgb(245 181 68 / 0.14);
  --danger:  #ff6b6b;  --danger-soft:  rgb(255 107 107 / 0.14);
  --info:    #5ab4ff;  --info-soft:    rgb(90 180 255 / 0.14);

  /* 카테고리 팔레트 10색 (검정 위 3:1 이상, Okabe-Ito 계열 기반) */
  --cat-1:  #e69f00; /* 호박 */
  --cat-2:  #56b4e9; /* 하늘 */
  --cat-3:  #00b386; /* 청록 초록 */
  --cat-4:  #f0e442; /* 노랑 */
  --cat-5:  #4c8dff; /* 파랑 */
  --cat-6:  #ff7a3d; /* 주황 빨강 */
  --cat-7:  #e58fc4; /* 분홍 */
  --cat-8:  #a78bfa; /* 연보라 */
  --cat-9:  #b7c0cc; /* 은회색 */
  --cat-10: #c9926b; /* 황토 */

  /* 모서리 */
  --radius-xs: 4px;   /* 배지, 키캡 */
  --radius-sm: 6px;   /* 버튼, 입력, 행 */
  --radius-md: 8px;   /* 카드, 드롭다운 */
  --radius-lg: 12px;  /* 대화상자, 큰 패널 */
  --radius-full: 9999px;

  /* 간격 (4px 단위) */
  --space-1: 4px;  --space-2: 8px;  --space-3: 12px; --space-4: 16px;
  --space-5: 20px; --space-6: 24px; --space-8: 32px; --space-10: 40px; --space-12: 48px;

  /* 그림자와 빛 */
  --shadow-sm: 0 1px 2px rgb(0 0 0 / 0.4);
  --shadow-md: 0 4px 16px rgb(0 0 0 / 0.45), 0 0 0 1px var(--border-subtle);
  --shadow-lg: 0 16px 48px rgb(0 0 0 / 0.6), 0 0 0 1px var(--border);
  --glow-accent: 0 0 0 1px var(--accent), 0 0 16px rgb(107 116 232 / 0.35);

  /* 동작 */
  --dur-fast: 100ms;   /* 호버, 눌림 */
  --dur-base: 160ms;   /* 대부분 */
  --dur-slow: 260ms;   /* 패널, 대화상자 */
  --dur-camera: 700ms; /* 은하 카메라 이동 */
  --ease-out: cubic-bezier(0.16, 1, 0.3, 1);
  --ease-in-out: cubic-bezier(0.65, 0, 0.35, 1);

  /* 레이아웃 */
  --sidebar-w: 240px;
  --topbar-h: 48px;
  --row-h: 36px;
  --panel-w: 360px;
}

[data-theme="light"] {
  color-scheme: light;
  --bg-0: #fafafc; --bg-1: #f3f3f8; --bg-2: #ffffff; --bg-3: #ececf3; --bg-4: #e1e1ec;
  --overlay: rgb(20 20 30 / 0.4);
  --border-subtle: rgb(0 0 0 / 0.06); --border: rgb(0 0 0 / 0.12); --border-strong: rgb(0 0 0 / 0.22);
  --text-1: #14141d; --text-2: #3d3f52; --text-3: #5d6076;
  --accent: #4f58d6; --accent-hover: #4349c2; --accent-text: #4349c2; --focus-ring: #4f58d6;
  --success: #12805a; --warning: #8a5a00; --danger: #c8302f; --info: #1d6fb8;
}
@media (prefers-reduced-motion: reduce) {
  :root { --dur-fast: 0ms; --dur-base: 0ms; --dur-slow: 0ms; --dur-camera: 0ms; }
}
```

대비 수치는 계산 도구로 다시 확인하지 않은 근사값이다. 구현 후 브라우저 개발자 도구의 대비 검사로 4.5:1(본문), 3:1(큰 글자, 아이콘)을 확인한다. 라이트 테마의 카테고리 색은 정하지 않았다(은하 화면은 항상 어두운 배경을 쓰므로 필요 없음).

색약 대응: 카테고리 색은 Okabe-Ito(색약 친화 팔레트로 널리 알려진 8색) 기반이고 일부를 검정 위에서 밝게 조정했다. 직접 색약 시뮬레이션으로 확인하지는 못했다. 그래서 색만으로 구분하지 않는다(8장 참조): 카테고리는 항상 이름 글자와 함께, 목록에서는 모양 아이콘(원, 사각, 삼각, 마름모, 오각, 별, 십자, 육각, 하트 대신 달 모양, 점선 원) 10종을 같이 쓴다.

---

## 4. 글꼴

### 불러오기 (오프라인 필수, 전부 번들)

```bash
npm i pretendard @fontsource-variable/geist-mono
```

```ts
// src/main.tsx 맨 위
import "pretendard/dist/web/variable/pretendardvariable-dynamic-subset.css";
import "@fontsource-variable/geist-mono";
```

- Pretendard 가변 폰트의 dynamic-subset 판은 글자 범위별로 나뉜 woff2 조각들을 쓴다. Vite가 이 파일들을 빌드 결과에 포함하므로 CDN이 필요 없다. (CSS 안의 상대 경로가 Vite에서 처리되는지 첫 빌드 때 `dist/assets`에 woff2가 들어갔는지 확인할 것. 이 부분은 직접 실행해 보지 못했다.) 문제가 있으면 `pretendardvariable.css`(전체, 용량 큼)로 바꾼다.
- CDN `<link>` 태그는 쓰지 않는다.

```css
:root {
  --font-sans: "Pretendard Variable", Pretendard, -apple-system, "Segoe UI", "Malgun Gothic", sans-serif;
  --font-mono: "Geist Mono Variable", "Geist Mono", ui-monospace, "Cascadia Mono", Consolas, monospace;
}
body { font-family: var(--font-sans); font-feature-settings: "tnum" 0; word-break: keep-all; line-break: strict; }
```

한국어는 `word-break: keep-all`을 기본으로 한다(단어 중간에서 줄이 끊기지 않게). 긴 URL과 파일명에는 `overflow-wrap: anywhere`를 따로 준다.

### 글자 역할표

| 역할 | 크기 / 줄 높이 | 굵기 | 글꼴 | 색 |
|---|---|---|---|---|
| 화면 제목 | 24 / 32px | 650 | sans | --text-1 |
| 섹션 제목 | 16 / 24px | 600 | sans | --text-1 |
| 본문 | 14 / 22px | 400 | sans | --text-2 |
| 문서 본문(변환된 글) | 15 / 26px | 400 | sans | --text-1 (너비 최대 72ch) |
| 목록 행 제목 | 14 / 20px | 500 | sans | --text-1 |
| 메타, 설명 | 12 / 16px | 400 | sans | --text-3 |
| 버튼, 탭 | 13 / 20px | 500 | sans | 상황별 |
| 배지 | 11 / 16px | 500 | sans | 상황별 |
| 숫자, 파일명, 경로, 단축키 | 12 / 16px | 450 | mono | --text-3 |

최소 글자 크기는 11px(배지 한정), 본문은 14px 이상. 한글은 굵기 650 이상에서 획이 뭉치지 않는지 눈으로 확인한다.

---

## 5. 컴포넌트 규칙

모두 shadcn/ui 구조(`components/ui/button.tsx` 등)로 만든다. 변형은 `class-variance-authority`로 정의한다.

### 버튼
- 높이: 기본 32px, 작게 28px, 크게 40px. 글자 13px/500. 모서리 `--radius-sm`.
- 변형: 기본(primary) 배경 `--accent`, 글자 `--text-on-accent`, 호버 `--accent-hover`; 보조(secondary) 배경 `--bg-3` + 경계 `--border`; 고스트 배경 투명, 호버 `--bg-3`; 위험 배경 `--danger-soft` + 글자 `--danger` + 경계 danger 30%, 확인 단계의 최종 버튼만 `--danger` 배경.
- 전환 `--dur-fast`. 눌림 시 `translateY(0.5px)`. 비활성은 투명도 0.45 + `cursor: not-allowed`. 화면당 primary 버튼은 한 개만.
- 처리 중: 왼쪽에 14px 스피너, 글자는 그대로, 클릭 불가.

### 입력창
- 높이 32px(검색창은 40px), 배경 `--bg-3`, 경계 `--border`, 모서리 `--radius-sm`, 안쪽 여백 0 12px. 포커스: 경계 `--accent` + 바깥 2px `--focus-ring` 링(30% 투명).
- 오류: 경계 `--danger` + 아래 12px 빨간 안내문과 아이콘. 안내문은 색 외에 글자로 이유를 쓴다.
- 라벨은 입력창 위(12px, `--text-3`), 입력 안 플레이스홀더에만 의존하지 않는다.

### 카드
- 배경 `--bg-2`, 경계 `--border-subtle`, 모서리 `--radius-md`, 안쪽 여백 16px. 호버 시 경계 `--border`(그림자 없음). 클릭 가능한 카드는 호버에서 배경 `--bg-3`.

### 목록 행 (가장 많이 쓰는 부품)
- 높이 36px(2줄형은 56px). 왼쪽부터: 종류 아이콘 16px, 제목(말줄임), 카테고리 배지, 상태 배지, 날짜(mono 12px, 오른쪽 정렬). 호버 `--bg-3`, 선택 `--accent-soft` + 왼쪽 2px `--accent` 막대, 키보드 포커스 링 표시.
- 행 호버 시 오른쪽에 동작 아이콘(열기, 편집, 휴지통)이 나타난다. 키보드로도 도달 가능해야 한다.

### 처리 상태 배지
작은 점(8px) + 글자. 색만이 아니라 점 모양과 글자로 구분한다.

| 상태 | 글자 | 점/아이콘 | 색 |
|---|---|---|---|
| 대기 | 대기 중 | 속 빈 원 | --text-3 |
| 변환 중 | 변환 중 | 도는 호 모양 | --info |
| 요약 중 | 요약 중 | 도는 호 모양(느리게) | --accent-text |
| 완료 | 완료 | 체크 | --success |
| 확인 필요 | 확인 필요 | 느낌표 삼각형 | --warning |
| 실패 | 실패 | X 원 | --danger |

배지 높이 20px, 모서리 `--radius-xs`, 배경은 해당 색의 `-soft`. 실패 배지를 누르면 원인과 "다시 시도" 버튼이 있는 작은 팝오버가 열린다.

### 카테고리 배지
카테고리 색 점(8px) + 모양 기호 + 이름. 배경은 `--bg-3`. 색은 점에만 쓰고 글자는 `--text-2`.

### 탭
- 밑줄형. 높이 36px, 선택 탭은 글자 `--text-1` + 하단 2px `--accent`, 나머지는 `--text-3`. 방향키로 이동(Radix Tabs).

### 대화상자 (Dialog / AlertDialog)
- 너비 480px(큰 것 640px), 배경 `--bg-2`, 경계 `--border`, 모서리 `--radius-lg`, 그림자 `--shadow-lg`, 뒤 `--overlay`. 열릴 때 `--dur-slow` `--ease-out`로 살짝 위로 8px 이동하며 나타남.
- 영구 삭제처럼 되돌릴 수 없는 동작은 AlertDialog로, 무엇이 지워지는지 개수와 이름을 쓰고, 기본 포커스는 "취소"에 둔다.

### 토스트
- 화면 오른쪽 아래, 너비 360px, 배경 `--bg-2` + 경계 + `--shadow-md`. 4초 후 사라짐(오류는 직접 닫을 때까지). 왼쪽에 의미 아이콘. 실행 취소 가능한 동작(휴지통 이동 등)은 "실행 취소" 버튼을 넣는다. 구현은 `sonner`. 스크린 리더용 `aria-live` 지원.

### 툴팁
- 지연 400ms, 배경 `--bg-4`, 글자 12px, 단축키는 mono 키캡으로 오른쪽에 표시. 아이콘만 있는 모든 버튼에 필수(접근 가능한 이름 `aria-label`도 같이).

### 명령 팔레트 (Ctrl+K / Cmd+K)
- 중앙 상단 640px, `cmdk` 사용. 맨 위에 입력창. 그룹: "이동"(화면), "동작"(새 메모, URL 추가, 테마 전환), "최근 항목", "카테고리". 항목은 36px 행, 선택 행 `--accent-soft`, 오른쪽에 단축키 키캡. 입력이 문장이면 맨 위에 "AI에게 묻기: …" 항목이 나온다(Enter 시 검색 결과 화면으로).

### 빈 상태
- 가운데 정렬. 선 아이콘 32px(`--text-3`), 한 줄 제목(16px/600), 한 줄 설명(14px/`--text-3`), 필요하면 primary 버튼 하나. 예) "아직 보관한 자료가 없습니다 / 파일을 끌어다 놓거나 URL을 붙여 넣어 보세요."
- 검색 결과 없음은 사용한 검색어를 보여주고 "다른 말로 검색해 보기" 제안을 둔다.

### 로딩 상태
- 목록과 카드는 **스켈레톤**(`--bg-3`에서 `--bg-4`로 1.4초 숨쉬듯 변하는 막대). 스피너는 버튼 안과 AI 답변 생성 중에만. 은하 화면은 "은하를 불러오는 중…" 문구와 가운데에서 퍼지는 점 몇 개(100,000 Stars의 로딩 방식을 참고, 문구는 우리 것).
- 500ms 안에 끝나는 일은 로딩 표시를 하지 않는다(깜빡임 방지).

### 끌어다 놓기 영역
| 상태 | 모양 |
|---|---|
| 기본 | 점선 1px `--border-strong`, 배경 `--bg-1`, 가운데 업로드 아이콘 + "파일을 여기에 끌어다 놓으세요" + "PDF, HWP, Word, Markdown, 텍스트" (12px) + 보조 버튼 "파일 선택" |
| 파일이 위로 올 때 | 경계 실선 `--accent`, 배경 `--accent-soft`, 문구 "놓으면 추가됩니다". 화면 전체에서도 드래그를 감지해 영역이 확대 |
| 지원 안 되는 형식 | 경계 `--danger`, 문구 "이 형식은 지원하지 않습니다" (색 + 글자 + 아이콘) |
| 업로드 중 | 파일별 행 + 진행 막대(높이 4px `--accent`) |
| 오류 | 행 오른쪽에 실패 배지 + "다시 시도" |

---

## 6. 전역 레이아웃과 단축키

- 1280px 이상 고정 설계. 왼쪽 사이드바 `--sidebar-w` 240px(접기 가능, 접으면 56px 아이콘 바), 위쪽 바 48px, 나머지가 본문. 본문 최대 너비는 1100px 가운데 정렬(은하 화면은 전체 사용).
- 사이드바 메뉴 순서: 홈, 검색, 은하, 카테고리, 변경 이력, 휴지통 / 아래쪽: 팀 관리, 설정. 현재 항목은 `--accent-soft` + 글자 `--text-1`.
- 위쪽 바: 왼쪽에 현재 위치(경로 표시), 가운데 검색 창 모양 버튼(누르면 명령 팔레트), 오른쪽에 처리 중 개수 배지.

| 단축키 | 동작 |
|---|---|
| Ctrl/Cmd + K | 명령 팔레트 |
| / | 검색 입력으로 이동 |
| G 다음 H / S / G / C | 홈 / 검색 / 은하 / 카테고리로 이동 (Linear식 두 키 조합) |
| N | 새 메모 |
| U | URL 추가 |
| J / K 또는 위/아래 | 목록에서 이동 |
| Enter | 열기 |
| E | 편집 |
| Delete / Backspace | 휴지통으로 |
| Esc | 닫기, 선택 해제 |
| ? | 단축키 도움말 |

입력창에 글자를 쓰는 중에는 한 글자 단축키를 끈다. 한글 입력기(IME) 조합 중에는 Enter로 확정되지 않도록 `isComposing`을 확인한다.

---

## 7. 화면별 구성

### 7-1. 홈
- 위에서 아래로: (1) 큰 검색창(높이 40px, 맨 위, 포커스는 `/`), (2) 두 칸 나란히: 왼쪽 끌어다 놓기 영역 높이 160px, 오른쪽 "URL 또는 메모 추가" 카드(탭 두 개: URL / 메모), (3) "최근 항목" 목록 행 10개(처리 상태 배지 포함, 처리 중 항목은 맨 위, 실시간으로 상태 변경), (4) "카테고리별" 카드 격자(3열, 카드마다 카테고리 점 + 이름 + 개수 + 최근 항목 3개 제목).
- 강조: 검색창과 드롭 영역. 나머지는 보조.

### 7-2. 검색 결과
- 왼쪽 70%: 맨 위에 "AI 답변" 카드(배경 `--bg-2`, 왼쪽 2px `--accent` 막대, 답변 14px/22px, 문장 끝에 각주 번호 [1][2] 작은 배지). 생성 중에는 글자가 줄 단위로 나타나고 스피너와 "중지" 버튼. 답변 아래 "근거 N건" 목록.
- 인용 [n]을 누르면 오른쪽 미리보기에 원문 해당 부분이 노란 배경이 아니라 `--accent-soft` 배경 + 밑줄로 표시.
- 아래에 일반 결과 목록(제목, 발췌 2줄, 카테고리 배지, 일치도는 숫자가 아닌 막대 + "높음/보통" 글자).
- 오른쪽 30% 필터: 카테고리, 형식, 기간. 근거가 없으면 AI 답변 카드 대신 "보관된 자료에서 근거를 찾지 못했습니다"를 표시하고 추측하지 않는다.

### 7-3. 문서 보기
- 3분할: 가운데 본문(변환된 글, 최대 72ch), 오른쪽 320px 정보 패널, 위쪽 제목 줄.
- 제목 줄: 제목(24px), 아래에 카테고리 경로 `자연과학 > 천문학 > 은하` (조각마다 클릭 가능, 구분 기호 `>`는 `--text-3`), 처리 상태 배지, 버튼: 편집, 원본 열기, 휴지통.
- 본문 위에 "AI 요약" 접이식 카드(기본 펼침), 아래에 변환된 글. 원본 파일 보기 탭과 변환 본문 탭 두 개.
- 오른쪽 패널: 정보(형식, 크기, 추가한 날, 출처 URL은 mono), "관련 항목" 5개(행 형식, 유사도 막대).
- 단축키: E 편집, O 원본 열기.

### 7-4. 편집
- 같은 3분할 구조. 가운데는 제목 입력 + 마크다운 편집기(왼쪽 입력 / 오른쪽 미리보기 전환, 기본은 편집만). 오른쪽 패널: 카테고리 선택(트리 선택기), 태그, 요약 수정(AI로 다시 만들기 버튼).
- 아래 고정 바: "취소"(고스트), "저장"(primary), 저장 안 된 변경이 있으면 왼쪽에 점 + "저장 안 된 변경". Ctrl/Cmd + S 저장. 이탈 시 확인 대화상자.

### 7-5. 은하 화면
10장에 자세히. 요약: 전체 화면 캔버스, 오른쪽 360px 패널, 왼쪽 아래 범례.

### 7-6. 카테고리 트리
- 왼쪽 360px 트리(행 32px, 들여쓰기 16px, 접기 화살표, 카테고리 색 점 + 이름 + 개수), 오른쪽에 선택한 카테고리 상세(이름, 색 선택 10칸 격자 + 모양 선택, 하위 카테고리, 소속 항목 목록).
- 트리 안 드래그로 이동, 이름 변경은 F2, 추가는 오른쪽 위 "+ 카테고리". 병합은 우클릭 메뉴. 삭제 시 소속 항목을 어디로 옮길지 묻는다.

### 7-7. 변경 이력
- 시간순 타임라인 목록. 행: 시각(mono, "11월 30일 14:32"), 누가(팀원 이름), 무슨 일(예: "카테고리 '천문학'을 '자연과학'으로 이동"), 대상 항목 링크. 위에 필터(사람, 종류, 기간). 각 행 오른쪽 "되돌리기"(가능한 것만, 고스트 버튼). 날짜별 묶음 머리글은 sticky.

### 7-8. 휴지통
- 목록 행 + 남은 일수("12일 후 영구 삭제", 보존 기간은 구현 시 설정 값). 선택 후 "복원"(primary), "영구 삭제"(위험, AlertDialog로 개수 확인). 위에 "휴지통 비우기" 고스트 위험 버튼. 비어 있으면 빈 상태 표시.

### 7-9. 팀 관리
- 위: 팀원 표(이름, 이메일 mono, 역할 배지: 관리자/편집자/보기, 마지막 활동, 행 끝 더보기 메뉴). 오른쪽 위 "팀원 초대"(primary, 대화상자: 이메일 + 역할). 역할 변경은 셀 안 드롭다운. 마지막 관리자는 제거/강등 불가(비활성 + 툴팁 이유).

### 7-10. 설정
- 왼쪽 세로 탭(일반, 외관, AI, 저장소, 단축키, 정보), 오른쪽 폼. 폼은 한 줄에 라벨(왼쪽 240px) + 컨트롤. 외관: 테마(어두움/밝음/시스템), 언어, 글자 크기(작게/보통/크게 = 13/14/16px 본문), 은하 효과 줄이기, 빛 번짐(bloom) 켜기(기본 꺼짐). AI: 모델/키 값은 마스킹 표시(`••••` + 마지막 4자), 저장 후 토스트.

---

## 8. 접근성

- 대비: 본문 글자 4.5:1 이상, 큰 글자(18px 이상 또는 14px 굵게)와 아이콘, 경계선 중 의미를 갖는 것은 3:1 이상. 장식용 경계선(`--border-subtle`)은 예외.
- 초점 링: 모든 조작 요소에 `outline: 2px solid var(--focus-ring); outline-offset: 2px`. `outline: none`은 대체 표시 없이 쓰지 않는다. 마우스 클릭에는 `:focus-visible`만 적용.
- 색만으로 구분하지 않기: 상태와 카테고리는 항상 글자 또는 모양을 함께 쓴다(5장 표). 오류는 아이콘 + 글자. 은하 화면의 별 색도 선택/호버 시 이름 라벨을 보여주고, 범례에는 모양 기호가 있다.
- 키보드: 모든 기능이 키보드로 가능해야 한다. 대화상자는 Radix가 초점을 가두고 Esc로 닫는다. 은하 화면은 캔버스 옆에 "항목 목록으로 보기" 전환(스크린 리더/키보드용 대체 보기)을 제공한다. 이것이 은하 화면의 접근 가능한 대안이다.
- 움직임 줄이기: `prefers-reduced-motion: reduce`이면 3장의 시간 변수가 0이 되고, 은하 자동 회전, 별 반짝임, 카메라 이동 애니메이션을 끈다(즉시 이동). 설정에도 같은 스위치 제공.
- 언어: `<html lang="ko">`, 영문 인용에는 `lang="en"`. 아이콘 버튼은 `aria-label`. 토스트는 `aria-live="polite"`(오류는 `assertive`).
- 클릭 영역 최소 28x28px(데스크톱 기준).

---

## 9. 은하 화면 (three.js)

### 9-1. 구조
- `@react-three/fiber` `<Canvas>`가 본문 전체를 채운다. 바탕 `#000000`(순검정), 안개 없음. 위쪽 바는 반투명 `--bg-0` 70% + blur 없음(성능). 오른쪽에 패널, 왼쪽 아래에 범례, 오른쪽 아래에 줌 +/- 및 "처음 위치" 버튼.
- 항목 하나 = 별 하나. 카테고리마다 구름(클러스터) 하나. 클러스터 중심은 카테고리 트리 순서에 따라 미리 계산해 고정하고(같은 데이터면 항상 같은 모양), 별 위치는 중심 주변의 가우시안 분포 + 얇은 나선 팔 형태. 하위 카테고리는 상위 클러스터 안의 작은 덩어리. 같은 카테고리 안에서 서로 비슷한 항목은 가깝게(임베딩 2D/3D 투영 사용 가능하면 그것을 따름).

### 9-2. 별 모양
- 모든 별을 **하나의 `THREE.Points`**로 그린다(별 수가 수천~수만이어도 호출 1회). 속성: `position`, `color`(카테고리색), `size`, `brightness`.
- 스프라이트: 작은 256x256 캔버스에서 만든 부드러운 원형 그라데이션 텍스처 1장(중심 흰색 불투명 -> 가장자리 투명, 반경 비율 0 / 0.25 / 1에서 알파 1 / 0.6 / 0). 외부 이미지 파일 불필요.
- 크기: 기본 6px(화면상), 중요 항목(열람 많음/연결 많음)은 최대 12px. 카메라 거리에 따라 `sizeAttenuation` 사용하되 최소 2px 보장.
- 색: 해당 카테고리의 `--cat-n`. 별 중심은 색을 40% 흰색과 섞어 밝게(빛나는 느낌), 가장자리는 순수 카테고리 색. 별 하나에 두 색을 쓰는 대신 텍스처 중심부 흰색 + 곱하기 색으로 구현.
- 최신성에 따른 밝기: 추가/수정한 지 7일 이내 1.0, 30일 이내 0.8, 1년 이내 0.6, 그 이상 0.4(투명도 아닌 밝기 값, 최소값 0.4는 어두운 별도 보이도록). 7일 이내 별에만 느린 맥박(주기 3초, 밝기 +-10%) — 움직임 줄이기 시 끔.
- 처리 중인 항목은 회색 은색(`--cat-9`)의 속 빈 링 모양(스프라이트 2번)으로 표시하고 처리 완료 시 카테고리 색으로 바뀜(0.5초 전환).

### 9-3. 클러스터 라벨 (줌 단계)
카메라 거리 d (단위는 장면 크기에 맞춰 조정하되 아래 비율):

| 줌 | 보이는 라벨 | 스타일 |
|---|---|---|
| 먼 거리 (전체) | 최상위 카테고리 이름 + 개수 | 14px/600, `--text-1`, 카테고리 색 점, 클러스터 중심 위 |
| 중간 | 하위 카테고리 이름 | 12px/500, `--text-2` |
| 가까이 | 별 근처 항목 제목(가까운 20개만, 겹치면 숨김) | 12px/400, `--text-2`, 말줄임 24자 |

라벨은 3D 텍스트 대신 **HTML 오버레이**(drei `<Html>` 또는 직접 위치 계산)로 그려 한글이 선명하게 보이게 한다. 단계 전환은 `--dur-base` 투명도 전환. 라벨은 초당 갱신이 아니라 카메라가 멈췄을 때 겹침 검사를 수행.

### 9-4. 호버와 선택
- 호버: 별 크기 1.5배, 가장자리에 흰 링, 근처에 툴팁 카드(제목 + 카테고리 배지 + 날짜, 최대 280px). 같은 카테고리 별은 유지, 다른 카테고리 별은 밝기 40%로 낮춤(Obsidian 방식). 연결(관련 항목)이 있으면 가는 선(1px, 카테고리 색 40%)으로 3~5개까지 표시.
- 선택(클릭): 카메라가 별 쪽으로 `--dur-camera` `--ease-in-out`으로 이동하고 별 주위에 2px `--focus-ring` 색 링. 오른쪽 패널이 `--dur-slow`로 밀려 나옴. Esc 또는 빈 곳 클릭으로 선택 해제.
- 선택된 별은 항상 라벨이 표시된다.

### 9-5. 오른쪽 패널 (360px)
- 선택 없음: 은하 요약(전체 항목 수, 카테고리별 개수 목록 = 범례와 연동, 최근 7일 추가 수).
- 선택 있음: 제목, 카테고리 경로, 상태 배지, AI 요약 3줄, 관련 항목 5개(클릭 시 카메라 이동), 버튼 "문서 열기"(primary), "편집"(보조). 닫기 X 버튼.
- 위에 은하 안 검색 입력.

### 9-6. 검색 강조
- 검색어를 넣으면 일치 항목 별은 크기 1.4배, 밝기 1.0, 흰 링, 나머지 전부 밝기 25%로 낮춤. 일치 수를 패널에 "12건 일치" 표시. Enter 시 일치 별들이 모두 보이도록 카메라를 맞춤(구 경계 계산). 지우면 `--dur-base`로 원상복귀.

### 9-7. 범례
- 왼쪽 아래, 배경 `--bg-1` 85% + 경계, 모서리 `--radius-md`. 카테고리 10줄(색 점 + 모양 기호 + 이름 + 개수), 줄 클릭 = 그 카테고리로 확대해 들어가기(FR118, 1-2-1), 눈 모양 버튼으로 숨기기. 카테고리가 10개를 넘으면 가장 큰 9개 + "기타"(`--cat-10`)로 묶는다.

### 9-8. 조작
- 마우스: 드래그 회전, 우클릭 드래그 이동, 휠 줌(`OrbitControls`, 감쇠 0.08). 키보드: 방향키 회전, +/- 줌, 0 처음 위치, F 선택 항목으로 이동, Tab으로 다음 별(가까운 순).

### 9-9. 내장 그래픽에서도 가볍게
- 별 전부 `Points` 한 개, 라벨/링/연결선만 별도(소수). 별 수 5만 이하에서 60fps 목표(측정은 하지 못함. 구현 후 개발자 도구로 확인).
- `devicePixelRatio`는 최대 1.5(`<Canvas dpr={[1, 1.5]}>`). 안티앨리어싱 끔(별 스프라이트는 이미 부드러움). 그림자, 실제 광원, 후처리 없음.
- **bloom(번짐)은 선택 기능이며 기본 꺼짐**. 설정에서 켜면 `@react-three/postprocessing`의 `Bloom`(강도 0.6, 임계값 0.2)을 지연 로딩(`React.lazy`)한다. 켠 상태에서 프레임이 30fps 아래로 떨어지면 자동으로 끄고 토스트로 알림.
- 카메라가 멈추고 맥박도 없으면 `frameloop="demand"`로 렌더링 중단(`invalidate()` 호출 시에만 그림).
- 위치/색 버퍼는 항목 변경 시 `needsUpdate`로 부분 갱신, 매 프레임 재생성 금지. 탭이 숨겨지면 렌더 중지.
- WebGL을 못 쓰는 환경: 은하 화면 대신 "이 환경에서는 은하 보기를 쓸 수 없어요. 목록으로 볼게요" 안내 후 목록 보기로 전환.

---

## 10. 사용할 npm 패키지

| 패키지 | 용도 | 라이선스 | 레퍼런스가 쓰는가 |
|---|---|---|---|
| tailwindcss | 스타일 | MIT | shadcn/ui 기반 |
| class-variance-authority, clsx, tailwind-merge | 변형/클래스 합치기 | Apache-2.0 / MIT / MIT | shadcn/ui 기본 |
| @radix-ui/react-* (dialog, alert-dialog, tabs, tooltip, dropdown-menu, popover, select, switch, scroll-area) | 접근 가능한 부품 | MIT | shadcn/ui 내부 |
| cmdk | 명령 팔레트 | MIT | shadcn/ui Command |
| sonner | 토스트 | MIT | shadcn/ui 현재 토스트 |
| lucide-react | 선 아이콘 | ISC | shadcn/ui 기본 |
| react-i18next, i18next | 다국어(이미 확정) | MIT | - |
| pretendard | 한글/영문 글꼴 | SIL OFL 1.1 | - |
| @fontsource-variable/geist-mono | 고정폭 글꼴 | OFL-1.1 (패키지 자체는 MIT 표기일 수 있음, 설치 후 확인) | Vercel Geist |
| three | 3D 엔진 | MIT | - |
| @react-three/fiber, @react-three/drei | React용 three, 카메라 조작/HTML 라벨 | MIT | - |
| @react-three/postprocessing | bloom(선택, 지연 로딩) | MIT | - |
| react-markdown, remark-gfm | 변환 본문과 요약 표시 | MIT | - |

라이선스 항목 중 shadcn/ui 관련 부품(CVA, sonner, lucide, drei, react-markdown 등)의 라이선스는 제가 알고 있는 일반 정보이며 이번 조사에서 각 저장소로 직접 확인하지 않았다. 설치 후 `npx license-checker --summary`로 확인할 것.

shadcn/ui는 패키지가 아니라 `npx shadcn@latest init`으로 부품 코드를 프로젝트에 복사한다. 그때 기본 색 변수 이름이 `--background` 등으로 생성되는데, 이를 3장의 변수에 연결(`--background: var(--bg-0)` 등)해서 쓴다.

---

## 11. 확인하지 못한 것 (정직한 목록)

- Vercel Geist 디자인 시스템, Raycast, Arc, Notion, Obsidian의 사용자 수/수상 수치는 확인하지 못했다. Linear 스타일의 인기는 디자인 블로그들(위 링크)의 서술 수준이며, 정량 지표(순위, 어워드)는 찾지 못했다.
- 비교 대상으로 더 인기 있는 다른 UI 시스템이 있는지(예: 다른 대형 컴포넌트 라이브러리)는 비교하지 못했다.
- GitHub 지구본, 수상작 three.js 은하 작품은 확인하지 못했다. 100,000 Stars는 페이지 구성만 확인했고 수상/방문 수치는 없다.
- Pretendard의 라이선스(OFL 1.1)는 GitHub API가 "기타"로만 표기했다. 한글 글꼴 간 인기 비교 수치도 없다.
- 대비 수치, 색약 시뮬레이션, Pretendard dynamic-subset의 Vite 번들 동작, 내장 그래픽 60fps는 실제 구현으로 검증하지 못한 설계 값이다.
