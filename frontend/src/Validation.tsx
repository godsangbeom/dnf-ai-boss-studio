import { Icon } from './Icon'
import type { Run, Attempt } from './AgentRun'
import { useState, useEffect } from 'react'
import type { Pattern, Point } from './pattern'

type Issue = { code: string; timeMs: number | null; attackIds: number[]; message: string; suggestion: string; field: string | null }
type Sample = { timeMs: number; safeRatio: number; reachableRatio: number }
export type Report = {
  status: 'PASS' | 'FAIL' | 'UNKNOWN'
  static: { status: string; overlaps: unknown[] }
  pathExists: boolean | null
  issues: Issue[]
  attackIds: number[]
  samples: Sample[]
  failureTimeMs:number|null
  path: (Point & { timeMs: number; holdMs:number })[]
  elapsedMs: number
  gridPx: number
  stepMs: number
}

function Ratios({ samples }: { samples: Sample[] }) {
  const [index, setIndex] = useState(0)
  const last = samples[samples.length - 1].timeMs
  const sample = samples[Math.min(index, samples.length - 1)]
  const line = (key: 'safeRatio' | 'reachableRatio') =>
    samples.map(s => [s.timeMs / (last || 1) * 1000, 100 - s[key] * 100].join(',')).join(' ')
  return <div className="ratios">
    <p>{sample.timeMs} ms　<em>안전 {(100*sample.safeRatio).toFixed(1)}%</em>　
      <span className="warn">도달 가능 {(100*sample.reachableRatio).toFixed(1)}%</span>　/ {last} ms까지</p>
    <svg viewBox="0 0 1000 100" preserveAspectRatio="none" role="img" aria-label="시간별 안전 및 도달 가능 격자 비율 0~100%">
      <polyline stroke="var(--mint)" points={line('safeRatio')} />
      <polyline stroke="#ffbe55" points={line('reachableRatio')} />
      <path stroke="white" d={`M${sample.timeMs / (last || 1) * 1000} 0v100`} />
    </svg>
    <input type="range" aria-label="검증 시각" min={0} max={samples.length-1} value={index}
      onChange={e => setIndex(Number(e.target.value))} />
  </div>
}

export function Validation({ pattern, initial, report, update, visible, toggle,run:record,attempt:a,saved }: {
  run?:Run;attempt?:Attempt;saved?:boolean
  pattern: Pattern; initial: string; report: Report | null; update: (r: Report | null) => void
  visible: boolean; toggle: (value: boolean) => void
}) {
  const [difficulty, setDifficulty] = useState(initial)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [controller] = useState(() => new AbortController())
  useEffect(() => () => controller.abort(), [controller])
  async function run() {
    setLoading(true)
    setError('')
    update(null)
    try {
      const res = await fetch('/api/validate?difficulty=' + difficulty, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(pattern),
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(12000)]),
      })
      if (!res.ok) throw new Error()
      update(await res.json())
    } catch {
      setError('검증 요청 실패 · 서버 연결과 설정을 확인하세요.')
    } finally {
      setLoading(false)
    }
  }
  const overall=record?.conflict?'CONSTRAINT_CONFLICT':a?.status==='PASS'?'SUCCESS':a?.status
  const searches=record?.attempts.filter(t=>t.search && t.attempt<=(a?.attempt??0))??[]
  const adopted=searches.filter(t=>t.attempt<(a?.attempt??0)).flatMap(t=>(t.search?.best??[]).flatMap((b,i)=>b.status==='PASS' &&
    JSON.stringify(b.pattern.attacks)===JSON.stringify(record?.attempts[t.attempt+1]?.after?.attacks)?['수정 '+(t.attempt+1)+'회 · '+(i+1)+'순위']:[]))
  const checks=[
    ['스키마 및 정적 검증',report?.static.status],
    ['무피격 경로',report?.pathExists==null?(report?'UNKNOWN':null):report.pathExists?'PASS':'FAIL'],
    ['명시 요구사항',a?.requirements?.status],
    ['기획 의도 보존',a?.attempt && a.intent?(a.intent.preserved?'PASS':'FAIL'):null],
  ]
  return <section className="validation">
    <h2><Icon name="shield"/>검증 결과 <small>{saved?'저장 기록':'Inspector'}</small></h2>
    <div className="verdict">{a?'기록된 종합 판정':'플레이 검증'} <b className={overall??report?.status}>{overall??report?.status??'대기'}</b></div>
    {record?.conflict && <p className="warn">{record.conflict.message}</p>}
    {record?.constraints?.unknown.map(v=><p key={v}>{v}</p>)}
    {checks.map(([k,v])=><div key={k} className="check">{k}<b className={v??''}>{v??'—'}</b></div>)}
    {a?.requirements?.violations.map((v,i)=><p key={i} className="FAIL">{v.field} · 요구 {JSON.stringify(v.expected)} / 실제 {JSON.stringify(v.actual)}</p>)}
    {!saved && <>
    <div className="controls">

      <select aria-label="검증 난이도" disabled={loading} value={difficulty}
        onChange={e => { setDifficulty(e.target.value); update(null) }}>
        <option value="easy">쉬움</option><option value="normal">보통</option><option value="hard">어려움</option>
      </select>
      <button disabled={loading} onClick={run}>{loading ? '검증 중…' : '공격 패턴 검증'}</button>
    </div></>}
    {!!report?.path.length && <label><input type="checkbox" checked={visible}
        onChange={e => toggle(e.target.checked)} /> 회피 경로 표시</label>}
    {error && <p role="alert" className="hit">{error}</p>}
    {report && <div role="status">
      <h3>{saved?'저장된 플레이 검증':'플레이 검증'} · {difficulty}</h3>
      <b className={report.status}>{report.status}</b>　정적 {report.static.status} · 중첩 {report.static.overlaps.length}구간 ·
      경로 {report.pathExists === null ? '미판정' : report.pathExists ? '있음' : '없음'} · {report.elapsedMs} ms
      <p>{report.gridPx}px / {report.stepMs}ms 격자 근사 · 무피격 기준 · 실제 조작 결과와 다를 수 있습니다.</p>
      {report.issues.map((e, i) => <p className="warn" key={i}>
        <b>{e.code} </b>{e.timeMs !== null && `${e.timeMs} ms · `}{e.attackIds.map(id => '#' + id).join(' ')} {e.message} {e.field} — {e.suggestion}
      </p>)}
      {report.issues.some(e=>e.code==='NO_PATH'||e.code==='FULL_GRID') && report.failureTimeMs!=null && <p className="FAIL">경로 소진 {report.failureTimeMs} ms</p>}
      {!!report.samples.length && <Ratios samples={report.samples} />}
    </div>}
    {record && <><h3>수정 후보 탐색</h3>
    {searches.length?<><p>평가 {searches.reduce((n,t)=>n+t.search!.tested,0)}건 · 통과 {searches.reduce((n,t)=>n+t.search!.passed,0)}건</p>
      <p>채택 후보 · 응답 일치　{adopted.join(', ')||'없음'}</p></>:<p>탐색 기록 없음</p>}
    <h3>속성 변경 · 직전 시도 대비</h3>
    {a?.changes.length?a.changes.map((c,i)=><div key={i} className="check">#{c.attackId} {c.field}<span><del>{JSON.stringify(c.before)}</del> → <em>{JSON.stringify(c.after)}</em></span></div>):<p>변경 기록 없음</p>}
    </>}
  </section>
}
