import { useEffect, useState } from 'react'

type Row = Record<string,string>
type Stats = {
  joint:number;calls:number;areaPct:number;input_tokens:number;output_tokens:number
  finalPlayPct?: number | null; jointPct?: number | null; jointGainPp?: number | null
  failRecoveryPct?: number | null; conflict?: number
  searchMs?: number; tested?: number; passedCandidates?: number; adopted?: number; offered?: number
  n: number; passPct: number | null; gainPp: number | null; recoveryPct: number | null
  distribution: Record<string, number>; meetsPct: number | null; medianMs: number | null
}
type Summary = {
  run: string; source: string; model: string | null; planned: number; complete: boolean
  actualCalls: number; uncertainCalls: number; methods: string[]; sections: Record<string, Record<string, Stats>>
}
const charts = { pass:'통과율', difficulty:'난이도', group:'요구사항', repairs:'수정 횟수', latency:'시간',
  tokens:'토큰', issues:'실패 원인', intent:'기획 보존' }
const pairedCharts = { joint:'두 조건 동시 성공', requirements:'명시 요구 충족', candidates:'후보 탐색',
  adoption:'후보 채택', outcomes:'충돌과 미판정' }
const sections = { all:'전체 실행', evaluable:'공통 판정 가능', easy:'쉬움', normal:'보통', hard:'어려움',
  general:'일반', challenge:'도전', tracking:'추적' }
const display = (v: number | null, unit: string) => v === null ? '—' : v.toFixed(2) + unit

export function Experiments() {
  const [verified,setVerified]=useState<string[]>([])
  const [rows,setRows]=useState<Row[]>([])
  const [runs, setRuns] = useState<Summary[]>([])
  const [name, setName] = useState('')
  const [group, setGroup] = useState('all')
  const [chart, setChart] = useState('joint')
  const [message, setMessage] = useState('')
  const run = runs.find(r => r.run === name) ?? runs[0]
  const paired = run?.methods.includes('D')
  const scope = run?.sections[group] ?? run?.sections.all
  const figures = paired ? {...charts, pass:'회피 검증', ...pairedCharts} : charts
  const selectedChart = chart in figures ? chart : 'pass'
  const full=run?.run==='full-v2' && run.source==='openai'
  const all=run?.sections.all, repairs=run?.sections.repairable
  const tokens=(v:Stats)=>v.input_tokens+v.output_tokens
  useEffect(()=>{void load()},[])
  async function load() {
    setMessage('불러오는 중…')
    try {
      const data=await fetch('/full-v2/snapshot.json').then(r=>r.json())
      setRuns([data.summary]);setRows(data.rows);setVerified(data.verified);setMessage('')
      const response=await fetch('/api/experiments',{signal:AbortSignal.timeout(5000)}).catch(()=>null)
      if(response?.ok && response.headers.get('content-type')?.includes('application/json')) setRuns([data.summary,...(await response.json()).filter((r:Summary)=>r.run!=='full-v2')])
    } catch { setMessage('실험 결과를 불러올 수 없습니다.') }
  }
  return <article className="experiments">
    <h1>생성 방식 비교 실험</h1>
    <p>{message}</p>
    {run && <>
      <select aria-label="실험 실행" value={run.run} onChange={e => {
        setName(e.target.value); setGroup('all'); setChart('pass')
      }}>
        {runs.map(r => <option key={r.run} value={r.run}>{r.source} · {r.run}</option>)}
      </select>
      <button onClick={load}>새로고침</button>
      <p className="warn">{run.source === 'mock' ? 'Mock 규칙 시연 · 실제 모델 성능 평가에서 제외' : 'OpenAI · ' + run.model}
       　계획 {run.planned}건 · {run.complete ? '완료' : '부분 실행'} · API 호출 한도 사용 {run.actualCalls}회
        {run.uncertainCalls > 0 && ` (확인 불가 ${run.uncertainCalls}회 포함)`}</p>
      {full && <><div className="metrics">
        {[
          ['전체 표본',all.D.n+'건','UNKNOWN '+all.D.distribution.UNKNOWN+' / '+all.D.n],
          ['A / B 동시 성공',display(all.A.jointPct??null,'%')+' / '+display(all.B.jointPct??null,'%'),all.A.joint+' / '+all.A.n+' · '+all.B.joint+' / '+all.B.n],
          ['D 동시 성공',display(all.D.jointPct??null,'%'),'+'+display(all.D.jointGainPp??null,'%p')+' · '+all.D.joint+' / '+all.D.n],
          ['수정 대상 성공','B '+repairs.B.joint+'/'+repairs.B.n+' · D '+repairs.D.joint+'/'+repairs.D.n,'동일 최초 패턴'],
          ['추가 수정 호출','B '+(all.B.calls-all.A.calls)+' · D '+(all.D.calls-all.A.calls),'공유 생성 제외'],
          ['D 평균 공격 면적 변화',display(repairs.D.areaPct,'%'),'수정 대상 '+repairs.D.n+'건'],
          ['엔진 교차 검증',verified.length+' / '+all.D.joint,'D 성공 경로 · HP 100']
        ].map(([label,value,note])=><section key={label}>{label}<strong>{value}</strong><small>{note}</small></section>)}
      </div>
      <p>A 단순 생성　 B 일반 재시도　 D 검증 피드백 + 후보 탐색　 |　총 토큰 B {tokens(all.B).toLocaleString()} → D {tokens(all.D).toLocaleString()} (+{(tokens(all.D)-tokens(all.B)).toLocaleString()})</p>
      <p>동시 성공은 두 조건과 최종 PASS가 필요합니다. 수정 대상은 일부 표본이며, 검증 통과가 재미와 밸런스를 보장하지 않습니다.</p></>}
      <select aria-label="표본 범위" value={group} onChange={e => setGroup(e.target.value)}>
        {Object.entries({...sections, ...(paired ? {eligible:'공통 판정 · 충돌 제외',repairable:'실제 수정 대상'} : {})})
          .map(([k,v]) => <option key={k} value={k}>{v}</option>)}
      </select>
      <div style={{overflowX:'auto'}}><table><thead><tr>
        {['방식','n','PASS / FAIL / UNKNOWN / ERROR',...(paired ? ['회피','명시 요구','동시 성공','개선','실패 회복','충돌'] :
          ['통과율','개선','실패 회복','명시 요구 충족']),'중앙값'].map(t => <th key={t}>{t}</th>)}
      </tr></thead><tbody>{[...run.methods].sort().map(a => {
        const r = scope[a]
        return <tr key={a}><td>{a}</td><td>{r.n}</td>
          <td>{['PASS','FAIL','UNKNOWN','ERROR'].map(s => r.distribution[s]).join(' / ')}</td>
          {paired ? <><td>{display(r.finalPlayPct ?? null,'%')}</td><td>{display(r.meetsPct,'%')}</td>
            <td><em>{display(r.jointPct ?? null,'%')}</em></td><td>{display(r.jointGainPp ?? null,'%p')}</td>
            <td>{display(r.failRecoveryPct ?? null,'%')}</td><td>{r.conflict}</td></> :
            <><td>{display(r.passPct,'%')}</td><td>{display(r.gainPp,'%p')}</td><td>{display(r.recoveryPct,'%')}</td>
            <td>{display(r.meetsPct,'%')}</td></>}<td>{display(r.medianMs,' ms')}</td></tr>
      })}</tbody></table></div>
      {paired && <p>회피와 명시 요구는 생성물별 진단입니다. 충돌과 UNKNOWN, ERROR는 동시 성공에서 제외합니다.
       　D 탐색 {scope.D.searchMs?.toFixed(1)} ms · 후보 통과 {scope.D.passedCandidates}/{scope.D.tested}
       　· 통과 후보 채택 {scope.D.adopted}/{scope.D.offered} (분모 0은 해당 없음)</p>}
      <div className="charts"><section><label>전체 실행 그래프　<select value={selectedChart} onChange={e => setChart(e.target.value)}>
        {Object.entries(figures).map(([k,v]) => <option key={k} value={k}>{v}</option>)}
      </select></label>
      <img alt="실험 결과 그래프" src={full?"/full-v2/"+selectedChart+".svg":`/api/experiments/${run.run}/${selectedChart}.svg`} />
      </section>
      {full && <section><h2>프롬프트별 종합 판정 <small>전체 {all.D.n}건</small></h2>
        <table><thead><tr>{['ID','난이도','A','B','D','D 수정'].map(k=><th key={k}>{k}</th>)}</tr></thead>
        <tbody>{rows.filter(r=>r.method==='D').map(r=><tr key={r.id}><td>{r.id}</td><td>{r.difficulty}</td>
        {rows.filter(t=>t.id===r.id).sort((a,b)=>a.method.localeCompare(b.method)).map(t=>
        <td key={t.method} className={t.conflict==='True'?'warn':t.status}>{t.conflict==='True'?'충돌':t.joint==='True'?'SUCCESS':t.status==='PASS'?'미충족':t.status}</td>)}<td>{r.repairs}</td></tr>)}</tbody></table></section>}
      </div>
    </>}
  </article>
}
