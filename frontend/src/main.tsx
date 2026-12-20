import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './style.css'
import { Simulator, Cases } from './Simulator'
import { Experiments } from './Experiments'
import { Icon } from './Icon'

function Health() {
  const [status, set] = useState(['확인 중',''])
  useEffect(() => {
    let active = true
    async function check() {
      let connected = false
      try {
        const get = async (path:string) => {
          const res = await fetch('/api/'+path,{signal:AbortSignal.timeout(4000),cache:'no-store'})
          if (!res.ok) throw Error()
          return res.json()
        }
        if ((await get('health')).status !== 'ok') throw Error()
        connected = true
        const {mode,model} = await get('runtime')
        if (active) set(['연결됨',mode==='mock'?'Mock · 모의':mode==='openai' && model?'OpenAI · '+model:'설정 미확인'])
      } catch { if(active) set(connected?['연결됨','설정 미확인']:['연결 실패','모드 미확인']) }
    }
    void check()
    const timer=setInterval(check,20000)
    return ()=>{ active=false; clearInterval(timer) }
  },[])
  return <div className="health" role="status"><span>{status[1]}</span><span><i className={status[0]==='연결됨'?'online':''}/>서버 {status[0]}</span></div>
}

function App(){
  const [tab,set]=useState(0)
  return <>
    <header>
      <div className="brand"><svg width="38" height="42" viewBox="0 0 40 42" fill="none" stroke="currentColor" strokeWidth="2.5"><path d="M20 2 37 11V30L20 40 3 30V11Z M9 13l11 7 11-7-4 14-7 5-7-5Z"/><path fill="currentColor" d="m20 9 3 4-3 3-3-3Z"/></svg>
      <div>DNF <em>AI</em> BOSS STUDIO<small>AI 기반 보스 패턴 생성 및 검증 도구</small></div></div>
      <nav>{['작업 공간','비교 실험','사례 분석'].map((s,i)=><button key={s} aria-pressed={tab===i} onClick={()=>set(i)}><Icon name={['grid','chart','layers'][i]}/>{s}</button>)}</nav>
      <Health/><small>개인 포트폴리오<br/>비공식 프로젝트</small>
    </header>
    <div hidden={tab!==0}><Simulator active={tab===0}/></div>
    {tab===1 && <Experiments/>}
    {tab===2 && <Cases/>}
  </>
}
createRoot(document.getElementById('root')!).render(<App/>)
