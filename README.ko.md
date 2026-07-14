# tokens_example (한국어)

🌐 **[English](README.md)** · **[한국어](README.ko.md)**

여러 AI 구독 서비스의 토큰/크레딧 사용량을 한 화면에 모으는
**셀프호스팅 대시보드 예제**입니다. 본인의 API 키만 꽂으면
`python -m core.server` 한 줄로 동작합니다.

이 저장소는 **3가지 인증/수집 패턴**을 보여주는 게 목적이고,
특정 상용 제품의 내부 구조나 URL을 노출하지 않습니다.

---

## 🎯 3개 프로바이더 → 패턴 매핑

실제 서비스를 운영하면서 분리된 3가지 통합 시나리오를 그대로 추상화했습니다.
각 패턴은 `providers/provider_X.py` 한 파일에 들어 있고, 자기 provider에 맞게
그대로 복사해 `ENDPOINT` / `COOKIE_FILE` / `BIN` 셋만 바꾸면 됩니다.

| 패턴 | 이 저장소의 파일 | 어떤 경우에 쓰는가 | **실 사용 예시** |
|---|---|---|---|
| **A — REST + Bearer 토큰** | `provider_a.py` | 공식 사용량 REST API를 키 발급해주는 곳 | **MiniMax Token Plan** — `/v1/token_plan/remains` 를 `MINIMAX_API_KEY` Bearer 로 호출 |
| **B — Cookie 인증 콘솔** | `provider_b.py` | 공식 API는 없고 콘솔 웹앱만 있는 곳 (브라우저 로그인 필요) | **Xiaomi MiMo Token Plan** — xvfb Chrome QR 로그인 → CDP로 쿠키 추출 → `/api/v1/tokenPlan/{detail,usage}` 2개 엔드포인트 호출 |
| **C — 로컬 CLI (+ 옵션 DOM 스크래핑)** | `provider_c.py` | 공식 API도 없고 콘솔 SPA도 의존성이 강한 곳 | **OpenCode Go** — `opencode stats --models` 출력을 정규식 파싱 + 로그인된 Chrome 탭에서 rolling/weekly/monthly % DOM 스크랩 |

각 프로바이더 함수는 **반드시** `def fetch() -> dict` 시그니처를 갖고
다음 셋 중 하나를 반환합니다:

```python
{"source": "api" | "cookie" | "cli", ...}   # 성공
{"source": "missing", "error": "..."}        # 인증 없음
{"source": "error",   "error": "..."}        # 수집 실패
```

이 3가지 source 값이 dashboard 카드의 좌측 보더 색깔 / 배지를 결정합니다.

---

## 📂 디렉토리 구조

```
tokens_example/
├── providers/                # 프로바이더 모듈
│   ├── provider_a.py         # Bearer 토큰 REST 패턴  → MiniMax Token Plan
│   ├── provider_b.py         # 쿠키 인증 콘솔 패턴   → Xiaomi MiMo Token Plan
│   ├── provider_c.py         # CLI + 옵션 DOM 패턴   → OpenCode Go
│   └── __init__.py
├── core/                     # 오케스트레이션 + stdlib HTTP 서버
│   ├── refresh.py            # python -m core.refresh → web/static/data.json
│   └── server.py             # python -m core.server --port 8765
├── web/static/
│   ├── index.html
│   ├── style.css
│   ├── app.js
│   └── data.json             # refresh.py가 생성, .gitignore 대상
├── .env.example
├── requirements.txt
├── pyproject.toml
├── LICENSE
├── README.md                 # 영문
└── README.ko.md              # 이 문서
```

---

## 🚀 빠른 시작

```bash
git clone https://github.com/upcha77/tokens_example
cd tokens_example

python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# .env 편집: PROVIDER_A_API_KEY 붙여넣기, PROVIDER_B 쿠키 경로 설정, ...

# 1) data.json 생성
python -m core.refresh

# 2) 로컬 서버
python -m core.server --port 8765

# 3) 브라우저로 http://127.0.0.1:8765 접속 → Refresh 버튼
```

DB 없고, 인증 없고, 빌드 스텝 없습니다.

---

## 🔍 패턴별 상세 동작

### 패턴 A — MiniMax Token Plan (REST + Bearer)

**왜 패턴 A인가?**
MiniMax는 콘솔에서 `MINIMAX_API_KEY` 를 발급해주고, 그 키로 사용량
엔드포인트를 누를 수 있는 가장 깔끔한 케이스입니다. 인증 실패나 누락은
`{"source": "missing", "error": "..."}` 로 명확히 끊어집니다.

**흐름**:
```
.env에서 PROVIDER_A_API_KEY 로드
  → https://api.example-a.com/v1/usage/remains  (실제 MiniMax: token_plan/remains)
  → Bearer 헤더
  → model_remains[0] 에서 5h_used / 5h_total / weekly_used / weekly_total 추출
  → {"source": "api", "windows": {"5h": {...}, "weekly": {...}}} 로 정규화
```

**핵심 함정** (코드에 주석으로 박혀 있음):
- 필드명이 `remains` 지만 실제 값은 **사용량** (예: `usage=109, total=1500` → 7.3% 사용)
- 응답이 `base_resp.status_code != 0` 이면 API 명시적 오류
- 키가 없으면 `{"source": "missing"}` 반환 → dashboard 카드에 노란색 경고

---

### 패턴 B — Xiaomi MiMo Token Plan (Cookie 인증 콘솔)

**왜 패턴 B인가?**
MiMo는 **공식 사용량 API가 없습니다**. 콘솔 웹앱(`platform.xiaomimimo.com`)이
전부인데, 콘솔은 Xiaomi 계정 세션 쿠키로만 동작합니다. API 키(`tp-xxxxx`)로는
절대 접근 안 됩니다.

**흐름**:
```
xvfb Chrome (CDP :9222) 띄우기
  → MiMo 콘솔에 QR/계정 로그인 (1회)
  → Network.getAllCookies 로 15개 가량 쿠키 추출
  → ~/.local/share/tokens_example/cookies_b.txt 에 저장
  → provider_b.fetch() 가 그 파일을 읽고
  → Cookie 헤더로 /api/v1/tokenPlan/detail + /api/v1/tokenPlan/usage 두 번 GET
  → planName, percent, items[plan_total_token].used/limit, currentPeriodEnd 파싱
  → {"source": "cookie", "used": ..., "total": ..., "remaining_days": ...} 정규화
```

**핵심 함정** (코드에 박혀 있음):
- ⚠️ 경로는 **camelCase** — `/api/v1/tokenPlan/*` (O), `/api/v1/token-plan/*` (X, 404).
  `kebab-case` 추측은 전부 실패. 정답은 DevTools Network 탭에서 직접 확인.
- ⚠️ 쿠키는 **세션 자격증명**입니다 — `chmod 600` 필수. SSH 개인키처럼 다루기.
- 쿠키 만료 주기 약 25~30일 → `mimo-cookie-extraction.py` 같은 도구로 재추출
  (xvfb Chrome에 MiMo 탭이 살아있으면 사용자 재로그인 0회)

---

### 패턴 C — OpenCode Go (로컬 CLI + 옵션 DOM 스크래핑)

**왜 패턴 C인가?**
OpenCode는 GitHub-CLI 스타일의 로컬 바이너리를 제공합니다. 사용량 통계는
`opencode stats --models` 로 텍스트 테이블을 뽑을 수 있고, 시간 윈도우 기반
%는 별도로 로그인된 Chrome SPA에서 긁어와야 합니다. 가장 까다로운 케이스.

**흐름 (CLI 부분)**:
```
subprocess.run(["opencode", "stats", "--models"])
  → 박스 문자(│ │) 구분선으로 모델별 4줄 블록 파싱
     모델명, Messages, Input Tokens, Output Tokens, Cost
  → _parse_token("4.4M") → 4_400_000 같은 K/M 변환 헬퍼
  → 모델 prefix (예: "opencode/") 필터 → 노이즈 모델 제외
  → {"source": "cli", "cli": {models, total_messages, total_input_tokens, ...}}
```

**흐름 (옵션 DOM 부분)**:
```
BROWSER_PAGE_URL 변수가 None 이면 이 단계는 통째로 스킵 — 빠르고 안전
↓
설정되어 있으면 Selenium + headless Chromium 으로 SPA 접속
  → WebDriverWait(30s) 동안 data-slot="usage-item" 셀렉터 등장 대기
  → JS 한 줄로 label (rolling/weekly/monthly) + 퍼센트 + 남은시간 추출
  → {"browser": {"quota": {rolling: {percent, reset_time}, ...}}, "source": "dom"}
```

**핵심 함정** (코드에 박혀 있음):
- ⚠️ `BROWSER_PAGE_URL = None` 으로 두면 DOM 스크래핑 코드 자체가 실행 안 됨.
  활성화 안 한 상태에선 Selenium 임포트조차 안 함.
- ⚠️ `innerText` 보다 **`data-slot` 속성** 추출이 SPA 리디자인에도 살아남음.
  텍스트 위치 의존 정규식은 1주일 후 깨짐.
- ⚠️ DOM 추출이 25초 안에 안 되면 React SSR HTML regex 폴백이 정답.
  `source: "http"` 배지 = 폴백 경로 표시일 뿐, 값 자체는 동일.

---

## 🔄 Refresh 흐름

```
[ Cron / 화면 Refresh 버튼 ]
        │
        ▼
  core.server  POST /refresh
        │
        ▼
  core.refresh.run() ──► all_providers() 레지스트리
        │                       │
        │            ┌──────────┼─────────────┐
        ▼            ▼          ▼             ▼
   provider_a    provider_b   provider_c   (당신의 것)
   (MiniMax)      (MiMo)      (OpenCode Go)
        │            │          │
        ▼            ▼          ▼
   data dict     data dict   data dict
   {windows}    {used/total}  {cli, browser}
        │            │          │
        └────────────┼──────────┘
                     ▼
       web/static/data.json   ◄── app.js 가 5분마다 폴링
                     ▼
                 dashboard 카드 렌더링
```

`try/except` 가 각 프로바이더 호출을 감싸므로 **하나가 깨져도 dashboard 자체는
살아있고**, 해당 카드만 `.card[data-source="error|missing"]` 으로 변색됩니다.

---

## ➕ 4번째 프로바이더 추가

1. `providers/provider_d.py` 생성
2. `def fetch() -> dict: ...` 구현, 정규화된 스키마로 반환
3. `providers/__init__.py:all_providers()` 에 한 줄 등록
4. dashboard 새로고침

`web/static/app.js:renderCard()` 가 결과 dict에 어떤 top-level 키가
있느냐를 보고 자동으로 어떤 형태로 렌더할지 결정합니다:

| 결과 키 | 렌더링 |
|---|---|
| `windows` | A 스타일 (5h/weekly 같은 nested 윈도우 + progress bar) |
| `used` + `total` | B 스타일 (flat 카운터 + percent + remaining_days) |
| `cli.models` | C 스타일 (집계된 모델별 통계) |
| `browser.quota` | C 보조 (rolling/weekly/monthly % 패널) |

새 프로바이더는 이 4종을 섞어 반환해도 dashboard 가 알아서 처리합니다.

---

## 🛡️ 안전 수칙

- `provider_b` 의 쿠키 파일은 세션 비밀키입니다 → **`chmod 600`**.
- `provider_c` 의 `BIN` 은 본인 PATH 의 신뢰할 수 있는 바이너리만 가리켜야 함.
- `core.server` 는 기본 `127.0.0.1` 바인딩 → 외부 노출 시 반드시
  Traefik/Caddy/nginx 뒤에 인증과 함께 두기 (dashboard 자체엔 인증 없음).

---

## 📄 라이선스

MIT. 자세한 내용은 `LICENSE`.
