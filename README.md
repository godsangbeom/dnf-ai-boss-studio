# DNF AI Boss Studio

한국어로 보스 공격을 설계하고, AI가 만든 패턴에서 **무피격 경로와 기획 조건을 함께 검증**하는 개인 포트폴리오 프로토타입입니다.

![실제 브라우저의 패턴 편집 작업 공간과 전투 화면](docs/screenshots/workspace.png)

네오플 또는 던전앤파이터의 공식 프로젝트가 아닙니다.

## 문제 정의

“도넛과 직선 공격이 겹치게 해 줘”라는 요청에 형식이 올바른 JSON을 얻어도 플레이어가 안전지대로 이동할 시간이 부족할 수 있습니다. 반대로 공격을 무작정 줄이면 기획자가 지정한 폭과 반경이 달라집니다. 이 도구는 두 실패를 구분하고, 수정 전후에 어떤 조건이 바뀌었는지 보여 줍니다.

## 주요 기능

- 원형·직선·부채꼴·도넛·추적 공격을 Canvas에서 재생하고 직접 조작합니다.
- 스키마, 난이도 규칙, 이동 중 충돌을 검사하고 복원한 경로를 키 입력으로 재생합니다.
- V2는 명시 조건을 추출하고 수정 후보를 검증합니다. 실패 시각과 공격 ID, 시도별 변경 내역을 확인할 수 있습니다.
- 저장한 실제 실험과 대표 사례 네 건을 API 키 없이 열 수 있습니다.

## 핵심 성과

실제 OpenAI 고정 30건에서 **동시 성공은 일반 재시도 1/30에서 복합 수정 9/30으로 26.67%p 증가**했습니다. D 성공 9건의 경로를 TypeScript 엔진에서 다시 실행해 모두 HP 100으로 종료했습니다. 19/30건은 판정을 보류했습니다.

[제출 근거](PORTFOLIO_EVIDENCE.md) · [기술 해설과 면접 질문](docs/TECHNICAL_GUIDE.md) · [최종 감사](docs/FINAL_AUDIT.md)

## 시스템 아키텍처

```mermaid
flowchart LR
  UI[React 작업 공간] -->|/api| API[FastAPI]
  API --> Agent[Python 에이전트]
  Agent --> Model[OpenAI 또는 mock]
  Model -->|선언형 JSON| Agent
  Agent --> Validator[스키마와 시공간 검증]
  API --> Validator
  Validator -->|경로와 진단| UI
  UI --> Engine[TypeScript 전투 엔진]
  Engine --> Canvas[Canvas]
  CLI[고정 실험 CLI] --> Agent
  CLI --> Files[시도별 JSON]
  Files --> Metrics[오프라인 집계]
  Metrics --> Dashboard[비교 실험]
  Snapshot[저장 스냅샷] --> Dashboard
  Snapshot --> Engine
```

## 시공간 기반 검증

800×480px 전장에서 반경 10px인 플레이어가 (400, 360)에서 출발합니다. 속도는 240px/s입니다. 공격은 `startMs`에 예고를 시작하고 `startMs + warningMs`부터 `durationMs` 동안 유효합니다.

[탐색기](backend/pathfinding.py)는 18px 격자에서 110ms마다 대기와 8방향 한 칸 이동을 검사합니다. 이동 도중에도 정수 1ms 시점의 충돌을 확인합니다. 마지막 층까지 남은 경로를 역추적하고 정수 키 입력으로 재검사합니다.

- **PASS**는 정적 규칙을 만족하고 재생 가능한 무피격 경로가 있는 경우입니다.
- **FAIL**에는 규칙 위반, 특정 시점의 전 격자 피격(FULL_GRID), 허용한 이동 경로 소진(NO_PATH)이 포함됩니다. 격자 실패만으로 연속 공간의 불가능성을 증명할 수 없습니다.
- **UNKNOWN**은 확정 실패가 없는 상태에서 추적 중심, 계산 한도, 해상도, 경로 재생 불일치 등으로 인증을 보류한 경우입니다. 에이전트는 요구 해석이 불분명해도 보류합니다.

## 하이브리드 자율 수정 에이전트

```mermaid
flowchart TD
  A[조건 추출과 최초 생성] --> B[패턴 및 필수 조건 검증]
  B --> C{판정}
  C -->|조건 충돌| D[완화안 제시 후 종료]
  C -->|불확실| E[UNKNOWN]
  C -->|통과| F[성공]
  C -->|실패| G{수정 가능 여부}
  G -->|중복 또는 정체 또는 한도| H[실패 종료]
  G -->|가능| I[적용 가능한 경우 후보 탐색]
  I --> J[검증 피드백으로 모델 수정]
  J --> B
  J -->|호출 오류| K[오류 종료]
```

한 번에 공격 하나의 수치 조정을 탐색합니다. 필수 조건과 기획 보존 기준을 지킨 후보 중 검증 통과를 우선하고, 이슈 수와 변경 비용 순으로 상위 3개를 전달합니다. 탐색당 최대 24회 평가와 3초 예산, 최초 생성 후 최대 3회 수정과 전체 120초 제한을 둡니다. 모델 응답은 다시 검증합니다.

## A/B/D 실험 설계와 결과

`full-v2`는 gpt-4.1-mini로 난이도별 10건씩 실행했습니다. 각 요청의 최초 응답과 검증 결과를 공유했습니다. A는 최초 생성, B는 상세 진단과 후보 없는 일반 재시도, D는 검증 피드백과 후보 탐색을 결합한 수정입니다.

|지표|A|B|D|
|---|---:|---:|---:|
|플레이 검증 PASS|9/30|9/30|17/30|
|독립 채점 명시 요구 충족|24/30|24/30|25/30|
|동시 성공|1/30 (3.33%)|1/30 (3.33%)|9/30 (30%)|
|동일 수정 대상에서 성공|0/8|0/8|8/8|
|UNKNOWN / 조건 충돌 (각 30건)|19 / 2|19 / 2|19 / 2|
|최초 생성 외 수정 호출|0|20|11|

동시 성공은 플레이 검증과 독립 요구 채점, 최종 에이전트 PASS를 모두 요구하며 충돌을 제외합니다. 수정 대상은 D가 실제 수정에 진입한 8건입니다. 전체 호출은 공유 최초 30 + B 20 + D 11 = **61회**입니다. D 수정 대상 8건의 패턴별 평균 변화율은 공격 면적 0%, 총 피해 −3.75%입니다. 면적은 화면 밖과 중복 영역도 포함한 기하학적 면적 합계입니다.

![전체 동시 성공률](experiments/results/full-v2/joint.svg)

[고정 입력](experiments/prompts.json) · [결과 보고서](experiments/results/full-v2/REPORT.md) · [분석 기록](experiments/results/full-v2/FINDINGS.md) · [CSV](experiments/results/full-v2/results.csv) · [요약](experiments/results/full-v2/summary.json)

## H07 · 도넛과 직선의 회피 경로 복원

최초 패턴은 예고 부족과 경로 소진으로 실패했습니다. D의 세 번째 수정에서 도넛 예고는 최초 200ms에서 460ms로, 직선 발동은 150ms에서 625ms로 바뀌었습니다. 총 피해 45와 면적을 유지하고 1,775ms까지 무피격으로 재생됩니다. [시도별 원본](experiments/results/full-v2/H07.json)

![H07 수정과 경로](docs/screenshots/h07-repair.png)

## E08 · 공격 사이의 공백 교정

210° 부채꼴 직후 원형 공격까지 허용된 공백은 0~200ms입니다. 최초 공백은 800ms였습니다. D는 두 번째 수정에서 부채꼴 종료 2,780ms, 원형 발동 2,800ms로 공백을 20ms까지 줄였습니다. [시도별 원본](experiments/results/full-v2/E08.json)

![E08 요구 검사](docs/screenshots/e08-requirements.png)

## N06 · 고정 조건 충돌

시작점 중심 반경 180px 원이 600ms에 발동합니다. 최대 이동은 144px이고 접촉을 피하려면 중심에서 190px를 초과해야 합니다. 이 경우 이동 거리 상한으로 충돌을 증명할 수 있습니다. 에이전트는 사용자 승인 없이 필수 조건을 바꾸지 않습니다. [시도별 원본](experiments/results/full-v2/N06.json)

![N06 거리 상한](docs/screenshots/n06-conflict.png)

## API 키 없는 오프라인 실행

검증 환경은 Windows PowerShell, Node.js 26, Python 3.12입니다. 각 명령 블록은 저장소 루트에서 새 창으로 시작합니다. 최초 의존성 설치에는 네트워크가 필요합니다.

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

[로컬 화면](http://127.0.0.1:5173)에서 **비교 실험**을 열고 **사례 분석 → H07 → D 자동 수정 → 수정 3회 · 최종 → 경로 재생**을 선택합니다. 서버 연결 실패 표시가 있어도 저장 자료는 동작합니다.

![오프라인 비교 실험](docs/screenshots/experiments.png)

새 패턴 검증과 모의 생성을 사용하려면 두 번째 창에서 실행합니다.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
$env:GENERATION_MODE = 'mock'
.\.venv\Scripts\python.exe -m uvicorn main:app --port 8000
```

## 실제 OpenAI 실행

실제 생성은 외부로 입력을 전송하며 과금될 수 있습니다. 모의 서버를 중지하고 새 창에서 `cd backend` 후 `if (!(Test-Path .env)) { Copy-Item .env.example .env }`를 실행합니다. 로컬 `backend/.env`에 `GENERATION_MODE=openai`, 계정에서 사용 가능한 `OPENAI_MODEL`과 `OPENAI_API_KEY`를 설정합니다. 프로세스 환경 변수가 파일보다 우선합니다. 위 uvicorn 명령으로 재시작하고 모드와 모델을 확인한 뒤 작업 공간에서 생성합니다. 키는 프론트엔드와 Git에 넣지 않습니다.

## 테스트와 실험 재현

모의 서버와 Vite를 켠 상태에서 실행합니다. 빌드에 TypeScript strict 타입 검사가 포함됩니다.

```powershell
cd backend
$env:GENERATION_MODE = 'mock'
.\.venv\Scripts\python.exe -m unittest discover
cd ../frontend
npm.cmd test
npm.cmd run build
node tests/validation-replay.mjs
```

저장된 실험을 재집계하려면 아래처럼 새 이름으로 복사합니다. 분석기가 CSV·요약·보고서·그래프를 쓰므로 원본을 보존합니다. 보고서와 요약의 실행명은 복사본 이름으로 바뀝니다.

```powershell
cd backend
$run = 'check-' + [guid]::NewGuid().ToString('N')
Copy-Item ../experiments/results/full-v2 "../experiments/results/$run" -Recurse
.\.venv\Scripts\python.exe analyze_experiment.py --run $run
```

실제 모델을 다시 호출하는 비교 실험은 별도 과금됩니다. 새 실행명으로만 `backend`에서 `.\.venv\Scripts\python.exe run_experiment.py --mode openai --strategy v2 --run new-v2 --full --with-b --max-calls 65`를 사용합니다. 호출 한도에 도달하면 미완료일 수 있고 재생성 결과는 달라질 수 있습니다.

## 기술 스택

React 19 · TypeScript · Vite · Canvas 2D · FastAPI · Pydantic · OpenAI Responses API와 Structured Outputs · unittest · Node.js test runner

## 프로젝트 구조

|경로|내용|
|---|---|
|`frontend/src`, `frontend/tests`|편집기, 전투 엔진, 렌더링, 재생 테스트|
|`frontend/public/full-v2`|서버 없이 읽는 스냅샷과 그래프|
|`backend`|API, 검증기, 에이전트, 실험 도구, 테스트와 잠금 파일|
|`shared`|패턴 스키마와 검증 예제|
|`experiments`|고정 입력, 평가 기준, 실제·모의 결과|
|`docs`|스크린샷, 기술 해설, 최종 감사|

## 한계와 향후 개선

고정 입력별 단일 실행이며 수정 대상은 8건입니다. 관측 차이에서 후보 탐색 단독 기여도를 분리할 수 없습니다. 후속 실험에서는 피드백만 제공하는 비교군과 반복 표본을 추가할 수 있습니다. 요구사항 추출의 미해석 수치와 대상 연결 오류를 먼저 줄이고, 추적 중심을 포함하는 탐색과 해상도 민감도 분석을 검토할 예정입니다. 무피격 경로가 있어도 사람이 반응할 수 있는지, 전투가 재미있는지는 별도 평가가 필요합니다.
