import { Icon } from './Icon'
import { AgentRun, type Run, type Attempt } from './AgentRun'
import { useEffect, useRef, useState } from 'react'
import data from './patterns.json'
import { duration, labels, phase, type Pattern } from './pattern'
import { advance, createGame, finished, type Game } from './engine'
import { draw } from './render'
import { Generator, sourceLabel, type Generated } from './Generator'
import { Validation, type Report } from './Validation'

const patterns = data as Pattern[]
const seconds = (ms: number) => (ms / 1000).toFixed(3) + 's'
const movement = new Set(['KeyW','KeyA','KeyS','KeyD','ArrowUp','ArrowDown','ArrowLeft','ArrowRight'])

function Timeline({ game, ids }: { game: Game; ids: number[] }) {
  const percent = (ms: number) => ms / game.total * 100 + '%'
  return <div className="tracks">
    <div className="row scale"><span>예고 / 발동 (s)</span><div>{Array.from({length:6},(_,i)=><time key={i} style={{left:i*20+"%"}}>{seconds(game.total*i/5)}</time>)}</div></div>
    {game.attacks.map(({data: a}, i) =>
      <div className={'row '+phase(a,game.time)+(ids.includes(i+1)?' problem':'')} key={i}>
        <span>#{i+1} {labels[a.type]} <time>{(a.startMs/1000)} / {(a.startMs+a.warningMs)/1000}</time></span>
        <div className="track">
          <div className={phase(a, game.time)} style={{left: percent(a.startMs), width: percent(a.warningMs+a.durationMs)}}
            title={seconds(a.startMs) + ' 예고 / ' + seconds(a.startMs + a.warningMs) + ' 발동'}>
            <i style={{width: 100 * a.warningMs / (a.warningMs+a.durationMs) + '%'}} />
          </div>
          <b style={{left: percent(game.time)}} />
        </div>
      </div>
    )}
  </div>
}

function Session({ pattern, difficulty, initialReport,run,attempt,saved,active,picker }: {
  run?:Run; attempt?:Attempt; saved?:boolean; active:boolean; picker?:React.ReactNode
  pattern: Pattern; difficulty: string; initialReport?: Report | null
}) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const overlay = useRef<HTMLCanvasElement>(null)
  const [report, setReport] = useState<Report | null>(initialReport ?? null)
  const [visible, setVisible] = useState(true)
  useEffect(() => {
    const ctx = overlay.current!.getContext('2d')!
    ctx.setTransform(2, 0, 0, 2, 0, 0)
    ctx.clearRect(0, 0, 800, 480)
    if (!visible || !report?.path.length) return
    ctx.strokeStyle = '#a1ff8c'
    ctx.lineWidth = 3
    ctx.beginPath()
    for (const p of report.path) ctx.lineTo(p.x, p.y)
    ctx.stroke()
    ctx.fillStyle = ctx.strokeStyle
    for (const p of report.path) ctx.fillRect(p.x-2, p.y-2, 4, 4)
  }, [report, visible])
  const [auto,setAuto]=useState(false)
  useEffect(()=>{if(!active) setRunning(false)},[active])
  const [game, setGame] = useState(() => createGame(pattern))
  const [running, setRunning] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [, refresh] = useState(0)
  const speedRef = useRef(speed)
  useEffect(() => { speedRef.current = speed }, [speed])
  const done = finished(game)
  const state = !game.hp ? '전투 불능' : done ? '종료' : running ? '재생 중' : game.time ? '일시정지' : '대기'

  useEffect(() => {
    const ctx = canvas.current!.getContext('2d')!
    draw(ctx, game)
    if (!running) return
    const keys = new Set<string>()
    function input(e: KeyboardEvent) {
      if (!movement.has(e.code)) return
      if (e.type === 'keyup') {
        keys.delete(e.code)
        return
      }
      if (auto || e.target instanceof HTMLTextAreaElement || e.ctrlKey || e.metaKey || e.altKey || e.target instanceof HTMLInputElement ||
          e.target instanceof HTMLSelectElement) return
      e.preventDefault()
      keys.add(e.code)
    }
    const pause = () => setRunning(false)
    window.addEventListener('keydown', input)
    window.addEventListener('keyup', input)
    window.addEventListener('blur', pause)
    let last = performance.now()
    let frame: number
    function tick(now: number) {
      const delta=Math.max(0,now-last)*speedRef.current
      if(auto && report){
        // Split frame time at each movement and wait boundary, retaining sub-ms remainder.
        const target=Math.min(game.total,game.time+game.remainder+delta)
        while(game.time+game.remainder < target && !finished(game)){
          const i=report.path.findIndex(p=>p.timeMs>game.time)
          if(i<1) {advance(game,target-game.time-game.remainder,new Set());break}
          const p=report.path[i], prev=report.path[i-1]
          const until=prev.timeMs+p.holdMs
          const movement=new Set<string>()
          if(game.time<until){
            if(Math.abs(p.x-prev.x)>1e-6) movement.add(p.x>prev.x?'KeyD':'KeyA')
            if(Math.abs(p.y-prev.y)>1e-6) movement.add(p.y>prev.y?'KeyS':'KeyW')
          }
          const boundary=game.time<until?until:p.timeMs
          advance(game,Math.min(boundary,target)-game.time-game.remainder,movement)
          if(target<=boundary) break
        }
      } else advance(game,delta,keys)
      last = now
      draw(ctx, game)
      refresh(game.time)
      if (finished(game)) setRunning(false)
      else frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => {
      cancelAnimationFrame(frame)
      window.removeEventListener('keydown', input)
      window.removeEventListener('keyup', input)
      window.removeEventListener('blur', pause)
    }
  }, [game, running, auto, report])

  function reset(auto=false, play=false){
    setGame(createGame(pattern))
    setAuto(auto)
    setRunning(play)
  }
  return <>
    <section className="arena">
      <h2><Icon name="target"/>전투 시뮬레이터 <small>{state}</small>
      {picker ?? <span>{pattern.name}</span>}</h2>
      <div className="viewport"><div className="field">
        <canvas ref={canvas} width="1600" height="960" aria-label="보스 전투 공간" />
        <canvas ref={overlay} width="1600" height="960" aria-label="대표 회피 경로" />
      </div></div>
      <footer><b className="blue">HP {game.hp}</b><progress value={game.hp} max="100" aria-label="HP"/>
       <span>{Math.round(game.player.x)}, {Math.round(game.player.y)} px</span>
       <span>WASD / 방향키</span><span className="warn">┄ 예고</span><span className="hit">━ 피해</span></footer>
      <div className="controls transport">
        <button className="play" onClick={() => done?reset(false,true):setRunning(!running)}>{running ? 'Ⅱ 일시정지' : done ? '↻ 다시 재생' : game.time ? '▶ 계속' : '▶ 재생'}</button>
        <button onClick={()=>{reset();setSpeed(1)}}>■ 정지</button>
        <button onClick={()=>{reset();setVisible(true)}}>초기화</button>
        <button disabled={!report?.path.length} aria-pressed={auto} onClick={()=>reset(true,true)}><Icon name="path"/>경로 재생</button>
        <strong>{seconds(game.time)} / {seconds(game.total)}</strong>
        {[0.5,1,2].map(value => <button key={value} aria-pressed={speed === value}
          onClick={() => setSpeed(value)}>{value}×</button>)}
      </div>
    </section>
    <section className="timeline">
      <h2><Icon name="time"/>공격 타임라인 <small>{game.attacks.length}개 공격</small><span className="warn">▧ 예고</span><span className="hit">■ 피해</span></h2>
      <Timeline game={game} ids={report?.attackIds ?? []} />
    </section>
    <section className="events"><h2><Icon name="logs"/>이벤트 로그 <small>{game.events.length}</small></h2>
      <div className="log">
        {!game.events.length && <p>발동 및 피격 기록이 표시됩니다.</p>}
        {game.events.map((e,i) => <div key={game.events.length-i} className={e.hit ? 'hit' : ''}>
          <time>{seconds(e.time)}</time>{e.text}
        </div>)}
      </div>
    </section>
    <Validation pattern={pattern} initial={difficulty} report={report} update={r=>{if(auto)reset();setReport(r)}}
      run={run} attempt={attempt} saved={saved} visible={visible} toggle={setVisible} />
  </>
}

export function Simulator({active}:{active:boolean}) {
  const [selected, select] = useState(0)
  const [result, setResult] = useState<Generated | null>(null)
  const [revision, setRevision] = useState(0)
  const choices = result ? [...patterns, result.pattern] : patterns
  const current = selected===patterns.length ? result : null
  return <main>
    <Generator result={result} onResult={value => {
      setResult(value)
      setRevision(n => n + 1)
      select(patterns.length)
    }} />
    <Session key={selected + '-' + revision} pattern={choices[selected]} active={active}
      picker={<select aria-label="공격 패턴" value={selected} onChange={e=>select(+e.target.value)}>
      {choices.map((p,i)=><option key={i} value={i}>{i===patterns.length && result ? sourceLabel[result.source]+' '+result.versionLabel:'프리셋 0'+(i+1)} · {p.name} · {seconds(duration(p))}</option>)}</select>}
      run={current?.run} attempt={current?.run?.attempts.find(a=>a.validation===current.report)}
      initialReport={current?.report} difficulty={current?.difficulty ?? 'normal'} />
  </main>
}

const cases = {
 H07:['복합 공격 자율 수정','도넛 예고 200 → 460ms · 면적과 총 피해 유지'],
 E08:['공격 간격 교정','수정 1회에서 회피 PASS, 요구 FAIL · 피해 공백 900 → 20ms (상한 200ms)'],
 N06:['물리적 조건 충돌','600ms에 144px 이동 가능 · 190px 초과 필요. 승인 없이 조건을 완화하지 않습니다.'],
 H10:['요구사항 추출 한계','규칙 기반 추출기가 220도 조건을 확정하지 못해 성공 집계에서 제외했습니다.']
}
type Id=keyof typeof cases
type Archive=Record<Id,Record<'D'|'B',Run>>
export function Cases(){
 const [data,set]=useState<Archive>()
 const [id,pick]=useState<Id>('H07')
 const [method,change]=useState<'B'|'D'>('D')
 const [index,show]=useState(-1)
 const [error,fail]=useState(false)
 useEffect(()=>{fetch('/full-v2/snapshot.json').then(r=>r.json()).then(d=>set(d.cases)).catch(()=>fail(true))},[])
 if(!data) return <p>{error?'저장 자료를 읽을 수 없습니다.':'저장 자료 불러오는 중…'}</p>
 const pair=data[id],run=pair[method],a=run.attempts.at(index)!
 return <main>
  <section className="generator saved" key={id}>
    <h2><Icon name="layers"/>사례 분석 <small>full-v2</small></h2>
    <p className="warn">OpenAI 저장 결과 · 오프라인 재생</p>
    {(Object.keys(cases) as Id[]).map(k=><button key={k} aria-pressed={k===id} onClick={()=>{pick(k);change('D');show(-1)}}><b>{k}</b>{cases[k][0]}</button>)}
    <p>{cases[id][1]}</p>
    <div className="actions">{(['B','D'] as const).map(m=><button key={m} aria-pressed={method===m} onClick={()=>{change(m);show(-1)}}>{m} {m==='B'?'재시도':'자동 수정'} · {pair[m].conflict?'충돌':pair[m].status}</button>)}</div>
    <h2>검증 이력 <small>저장된 시도 선택</small></h2>
    {run.attempts.map((t,i)=><button key={i} aria-pressed={a===t} onClick={()=>show(i)}>
      {i?'수정 '+i+'회':'공유 최초 패턴'}{i===run.attempts.length-1 && !t.rejection?' · 최종':i && t.rejection?' · 거부':''}
      <span className={t.status}>{run.conflict?'충돌':t.status}</span></button>)}
    <details><summary>실행 기록 및 JSON</summary><AgentRun saved run={run} choose={(_,r)=>show(run.attempts.findIndex(t=>t.validation===r))}/></details>
  </section>
  <Session key={id+method+a.attempt} pattern={a.after!} initialReport={a.validation} difficulty={run.difficulty} run={run} attempt={a} saved active/>
 </main>
}
