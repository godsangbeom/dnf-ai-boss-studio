# DNF AI Boss Studio 개발 규칙

- PLAN.md의 현재 단계에 집중한다. 21시간 내 시연과 재현 가능한 검증을 우선한다.
- frontend/src는 React 화면과 Canvas 렌더링을 담당한다. TypeScript strict를 유지하고 시뮬레이션 계산은 렌더링과 분리한다.
- backend는 FastAPI 진입점과 패턴 스키마, 검증, LLM 호출을 담당한다. API 경로는 /api 아래에 둔다.
- 패턴은 선언형 JSON으로 제한한다. 모델 출력을 코드로 실행하지 않는다. 좌표와 시간 단위, 허용 범위를 명시한다.
- API 키는 백엔드 환경 변수로만 읽는다. 키와 원문 요청을 로그나 Git에 남기지 않는다.
- 검증 규칙을 바꾸면 정상, 경계, 실패 사례를 함께 테스트한다. 자동 수정에는 횟수와 시간 제한을 둔다.
- 비교 실험에서는 동일한 최초 응답과 검증기를 사용한다. 실제 모델 호출 결과와 모의 결과를 구분한다.
- 변경 후 frontend에서 npm run build, backend에서 가상환경 Python으로 python -m unittest discover를 실행한다. 테스트 수가 0이면 검증으로 간주하지 않는다. 초기화 단계에서는 서버와 Vite 프록시의 /api/health 응답을 직접 확인한다.
- package-lock.json과 Python 의존성 잠금 파일은 함께 관리한다. 생성물과 가상환경은 커밋하지 않는다.
