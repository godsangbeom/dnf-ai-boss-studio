import type { Pattern } from './pattern'
import type { Generated } from './Generator'
import type { Report } from './Validation'

export type Attempt = {
  after?: Pattern
  requirements?: { status: string; violations: {field:string; expected:unknown; actual:unknown}[] }
  search?: { best?: {pattern:Pattern;status:string}[]; state:string; tested:number; passed:number; elapsedMs:number }
  stagnant?: boolean
  attempt: number; status: string; validation: Report | null
  changes: { attackId: number | null; field: string; before: unknown; after: unknown }[]
  explanation: string | null; rejection: string | null
  intent: { preserved: boolean; reasons: string[]
    delta: { count: number; durationMs: number; damage: number; types: Record<string, number> } } | null
  llmMs: number | null; validationMs: number | null; cumulativeMs: number
  tokens: { total_tokens?: number } | null
}
export type Run = {
  strategy?: string
  conflict?: {message: string; alternatives:string[]} | null
  constraints?: {unknown:string[]} | null
  state: string; source: Generated['source']; difficulty: string; status: string | null
  initial: Pattern | null; final: Pattern | null; attempts: Attempt[]
  elapsedMs: number; repairCount: number; llmCalls: number; reason: string
  baseline: { status: string }; mode: string
}

const states: Record<string, string> = {
  SEARCHING: '수정 후보 탐색 중',
  GENERATING: '초기 생성 중', VALIDATING: '검증 중', REPAIRING: '수정 중', VALIDATED: '검증 완료',
}
const reasons: Record<string, string> = {
  CONSTRAINT_CONFLICT: '필수 조건과 무피격 경로가 충돌합니다.',
  NO_FEASIBLE_CANDIDATE: '제한된 탐색에서 해결 후보를 찾지 못했습니다.',
  STAGNATION: '개선 없는 미세 수정 반복', REQUIREMENTS: '필수 조건 위반', UNCERTAIN: '요구사항 해석 미확정',
  PASS: '무피격 경로 확인', SIMPLE_ONLY: '단순 생성 종료', REPAIR_LIMIT: '수정 3회 한도 도달',
  DUPLICATE: '같은 공격 배열이 반복되어 중단', TRACKING: '추적 중심이 과거 이동 경로에 따라 달라져 경로 검증 불가',
  TRACKING_REQUIRED: '요청한 추적 공격이 응답에 없어 채택하지 않았습니다. 추적 경로 검증은 지원되지 않습니다.',
  UNVERIFIED: '경로 미확정', API_ERROR: 'OpenAI 호출 실패', API_TIMEOUT: '모델 응답 시간 초과',
  TOTAL_TIMEOUT: '전체 실행 시간 초과', INCOMPLETE: '모델 응답 미완료', INTERNAL: '처리 오류',
  INTENT: '기획 보존 조건 위반', SCHEMA: '패턴 형식 오류', INVALID_JSON: '잘못된 JSON 응답',
}

export async function execute(prompt: string, difficulty: string, mode: string, progress: (s: string) => void, strategy = 'v1') {
  const response = await fetch('/api/generate-and-repair', {
    method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/x-ndjson' },
    body: JSON.stringify({prompt, difficulty, mode, strategy}), signal: AbortSignal.timeout(130000),
  })
  if (!response.ok) throw new Error((await response.json()).detail)
  if (!response.body) throw new Error('응답이 없습니다.')
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let pending = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) throw new Error('결과 수신 전에 연결이 종료되었습니다.')
    const lines = (pending + value).split('\n')
    pending = lines.pop()!
    for (const line of lines) {
      if (!line) continue
      const event = JSON.parse(line)
      if (event.attempts) return event as Run
      progress(`${event.source === 'mock' ? 'Mock' : 'OpenAI'} · ${event.attempt ? '수정 ' + event.attempt + '회' : '최초'} · ${states[event.state]}`)
    }
  }
}

function download(run: Run) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([JSON.stringify(run, null, 2)], {type:'application/json'}))
  link.download = `pattern-${run.source}-${Date.now()}.json`
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}

export function AgentRun({run, choose, saved}: {
  saved?: boolean; run: Run; choose: (pattern: Pattern, report: Report | null, label: string) => void
}) {
  const mock = run.source === 'mock'
  const last = run.attempts.filter(a => a.validation && !a.rejection).at(-1)
  return <div className="agent-run">
    <div role="status">
      <b>{mock ? 'Mock · 규칙 기반 시연' : saved ? 'OpenAI · 저장 기록' : 'OpenAI · 실제 호출'}</b>　
      {run.strategy} · {run.baseline.status} → <b className={run.status ?? 'FAIL'}>{run.status ?? 'ERROR'}</b>　
      {reasons[run.reason]} · 수정 {run.repairCount}회 · LLM {run.llmCalls}회 · {run.attempts.every(a=>a.tokens?.total_tokens!=null) ? run.attempts.reduce((n,a)=>n+a.tokens!.total_tokens!,0).toLocaleString() : "—"} 토큰 · {run.elapsedMs} ms
    </div>
    {run.conflict && <p className="warn">{run.conflict.message} · 대안 {run.conflict.alternatives.join(' / ')}.
      동의하는 경우에만 요구사항을 직접 바꿔 새로 실행하세요.</p>}
    {run.constraints?.unknown.map(s => <p className="warn" key={s}>{s}</p>)}
    <div className="actions">
      <button disabled={!run.initial} onClick={() => choose(run.initial!, run.attempts[0].validation, '최초')}>최초 패턴 선택</button>
      <button disabled={!run.final} onClick={() => choose(run.final!, last?.validation ?? null,
        last?.attempt ? '수정 ' + last.attempt + '회' : '최초')}>
        {run.state === 'SUCCESS' ? '최종 패턴 선택' : '마지막 유효 패턴 선택'}</button>
      <button onClick={() => download(run)}>결과 JSON 다운로드</button>
    </div>
    <ol>{run.attempts.map(a => <li key={a.attempt}>
      <b>{a.attempt ? '수정 ' + a.attempt + '회' : '최초 생성'} · <span className={a.status}>{a.status}</span></b>
      {a.requirements && <p>플레이 검증 {a.validation?.status} · 요구 검증 {a.requirements.status}
        {a.stagnant && ' · 개선 없는 미세 수정'}</p>}
      {a.requirements?.violations.map((v,i) => <p key={i}>{v.field} · 요구 {JSON.stringify(v.expected)} / 실제 {JSON.stringify(v.actual)}</p>)}
      {a.search && <p>탐색 {a.search.tested}건 · 통과 {a.search.passed}건 · {a.search.elapsedMs} ms</p>}
      {a.rejection && <span className="hit">　{reasons[a.rejection]} {a.validation && `(검증기 ${a.validation.status})`}</span>}
      <p>검증 {a.validationMs ?? '—'} ms · 누적 {a.cumulativeMs} ms
        {!mock && ` · LLM ${a.llmMs ?? '—'} ms · 토큰 ${a.tokens?.total_tokens ?? '미제공'}`}</p>
      {a.validation?.issues.map((e, i) => <p key={i} className="warn">
        {e.code} {e.timeMs !== null && `${e.timeMs}ms`} {e.attackIds.map(id => '#' + id).join(' ')} · {e.message} · {e.suggestion}
      </p>)}
      {a.explanation && <p>{mock ? 'Mock 규칙 설명' : '모델 설명'} · {a.explanation}</p>}
      {a.attempt > 0 && a.intent && <p>최초 대비 기획 지표 {a.intent.preserved ? '충족' : a.intent.reasons.join(', ')} ·
        공격 수 Δ{a.intent.delta.count} · 총 피해 Δ{a.intent.delta.damage} · 길이 Δ{a.intent.delta.durationMs}ms</p>}
      {!!a.changes.length && <details open={a.changes.length <= 6}>
        <summary>실제 변경 {a.changes.length}건</summary>
        {a.changes.map((c, i) => <div key={i}>{c.attackId && '#' + c.attackId} {c.field}　
          <del>{JSON.stringify(c.before)}</del> → <em>{JSON.stringify(c.after)}</em></div>)}
      </details>}
    </li>)}</ol>
  </div>
}
