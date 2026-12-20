import { useState } from 'react'
import { Icon } from './Icon'
import type { Pattern } from './pattern'
import { AgentRun, execute, type Run } from './AgentRun'
import type { Report } from './Validation'

export type Generated = {
  source: 'mock' | 'openai'; pattern: Pattern; difficulty: string
  run?: Run; report?: Report | null; versionLabel?: string
}
export const sourceLabel = { mock: 'Mock · 모의', openai: 'OpenAI · 실제' }

export function Generator({ result, onResult }: {
  result: Generated | null
  onResult: (value: Generated) => void
}) {
  const [prompt, setPrompt] = useState('')
  const [difficulty, setDifficulty] = useState('normal')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [check,setCheck]=useState(true)
  const [mode, setMode] = useState('v2')
  const [progress, setProgress] = useState<string[]>([])
  const [run, setRun] = useState<Run | null>(null)

  async function generate(mode:string) {
    if(loading || !prompt.trim()) return
    setLoading(true)
    setError('')
    setRun(null)
    setProgress(['요청 중…'])
    try {
      if (mode !== 'legacy') {
        const value = await execute(prompt.trim(), difficulty, mode === 'v2' ? 'agent' : mode,
          step=>setProgress(prev=>[...prev,step]), mode === 'v2' ? 'v2' : 'v1')
        setRun(value)
        const last = value.attempts.filter(a => a.validation && !a.rejection).at(-1)
        if ((value.final || value.initial) && value.state !== 'ERROR') {
          onResult({ source: value.source, difficulty, run:value, pattern: value.final ?? value.initial!, report: last?.validation ?? value.attempts[0].validation,
            versionLabel: last?.attempt ? '수정 ' + last.attempt + '회' : '최초' })
        }
        return
      }
      const response = await fetch('/api/generate', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ prompt: prompt.trim(), difficulty }),
        signal: AbortSignal.timeout(50000),
      })
      const data = await response.json()
      if (!response.ok) {
        setError(typeof data?.detail === 'string' ? data.detail : '패턴 생성에 실패했습니다.')
        return
      }
      if (!['mock', 'openai'].includes(data.source) || data.pattern?.version !== 1 ||
          !Array.isArray(data.pattern.attacks) || !data.pattern.attacks.length) {
        setError('패턴 응답 형식을 확인하세요.')
        return
      }
      onResult({ ...data, difficulty })
    } catch (e) {
      setError(e instanceof DOMException && e.name === 'TimeoutError'
        ? '생성 시간이 초과되었습니다.' : e instanceof Error && !(e instanceof TypeError || e instanceof SyntaxError)
          ? e.message : '생성 서버 연결을 확인하세요.')
    } finally {
      setLoading(false)
    }
  }

  return <section className="generator">
    <h2><Icon name="magic"/> AI 패턴 생성</h2>
    <form onSubmit={event => { event.preventDefault(); void generate(mode) }}>
      <div className="line"><label htmlFor="prompt">패턴 요구사항</label>
        <select className="examples" aria-label="예제 불러오기" disabled={loading} value="" onChange={e=>setPrompt(e.target.value)}>
        <option disabled value="">예제 불러오기</option>
        {['보스 중심에서 도넛 공격 후 전방에 폭 160px 직선 공격을 발동해 줘.','반경 100px 원형 공격 3개를 왼쪽부터 순서대로 발동해 줘.','부채꼴과 직선 공격을 겹치되 피할 공간을 남겨 줘.'].map((v,i)=><option key={v} value={v}>{['도넛과 직선','원형 연쇄','중첩 공격'][i]}</option>)}
        </select></div>
        <textarea id="prompt" value={prompt} maxLength={1000} disabled={loading} required
          onChange={e => setPrompt(e.target.value)} placeholder="10초 동안 추적 공격과 부채꼴 공격을 번갈아 사용" />
      <div className="options"><label>난이도
        <select value={difficulty} disabled={loading} onChange={e => setDifficulty(e.target.value)}>
          <option value="easy">쉬움</option><option value="normal">보통</option><option value="hard">어려움</option>
        </select>
      </label>
      <label>자동 수정 전략
        <select value={mode} disabled={loading} onChange={e => setMode(e.target.value)}>
          <option value="agent">V1 · 검증 피드백</option>
          <option value="v2">V2 · 요구 검증 + 탐색</option>
        </select>
      </label>
      </div>
      <label className="opt"><input type="checkbox" checked={check} disabled={loading} onChange={e=>setCheck(e.target.checked)}/> 단순 생성 시 플레이 검증 포함</label>
      <div className="actions">
      <button type="button" disabled={loading||!prompt.trim()} onClick={()=>void generate(check?'simple':'legacy')}>단순 생성</button>
      <button type="button" className="play" onClick={()=>void generate(mode==='agent'?'agent':'v2')} disabled={loading || !prompt.trim()}>{loading ? '실행 중…' :
        '생성 및 자동 수정 '+(mode==='agent'?'V1':'V2')}</button></div>
    </form>
    <h2><Icon name="layers"/> 실행 이력 <small>{loading?'실행 중':error||run?.state==='ERROR'?'오류':progress.length?'완료':'대기'}</small></h2>
    {!progress.length && <div className="empty">{prompt.trim()?'생성 준비 완료':'요구사항을 입력하거나 예제를 선택하세요.'}<br/>생성과 검증 단계가 여기에 기록됩니다.</div>}
    <div role="status">{progress.slice(loading?0:1).map((v,i)=><p key={i}>›　{v}</p>)}</div>
    {error && <p role="alert" className="hit">{error}</p>}
    {run && <AgentRun run={run} choose={(pattern, report, versionLabel) =>
      onResult({ run, source: run.source, difficulty: run.difficulty, pattern, report, versionLabel })} />}
    {result && <details>
      <summary>선택한 생성 JSON · {sourceLabel[result.source]} · {result.versionLabel} {result.pattern.name}</summary>
      <pre>{JSON.stringify(result.pattern, null, 2)}</pre>
    </details>}
  </section>
}
