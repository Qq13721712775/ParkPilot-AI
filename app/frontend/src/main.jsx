import React, {useEffect, useRef, useState} from 'react'
import {createRoot} from 'react-dom/client'
import { History, Plus, ArrowUp, ArrowLeft, X, MapPinned, Clock3, Info, RollerCoaster, Trash2,
  MessageCircle, Bookmark, LoaderCircle, CalendarDays, ChevronRight, MapPin, Undo2, Check } from 'lucide-react'
import {Controls,RideList,prettyDay,lengthLabel} from './controls.jsx'
import {Trip, RouteButtons, Evidence, Cited} from './Itinerary.jsx'
import Panorama from './Panorama.jsx'
import '@fontsource-variable/dm-sans'
import '@fontsource-variable/fraunces'
import '@fontsource-variable/fraunces/wght-italic.css'
import './style.css'
const ParkMap=React.lazy(()=>import('./ParkMap.jsx'))

async function api(path,data,method){
  const options = {method: method || (data == null ? 'GET' : 'POST')}
  if (data != null) {
    options.headers = {'Content-Type': 'application/json'}
    options.body = JSON.stringify(data)
  }
  const res = await fetch('/api/' + path, options)
  if(!res.ok){
    const msg=await res.json().catch(()=>({}))
    throw new Error(typeof msg.detail==='string'?msg.detail:'The service is unavailable. Please try again.')
  }
  return res.json()
}
function Compass(){
  return <svg viewBox="0 0 42 42" className="compass" aria-hidden="true">
    <circle cx="21" cy="21" r="21" fill="#125747"/><g transform="rotate(39 21 21)">
    <path fill="#ffbc58" d="M21 3L28 21H14Z"/><path fill="#fffcf0" d="M21 39L28 21H14Z"/>
    <circle cx="21" cy="21" r="3.1" fill="#125747"/></g></svg>
}
const starters=[['Plan my day',MapPinned],['Explore rides',RollerCoaster],['Check waits',Clock3],['Park info',Info]]
const topics=['How many rides are listed in ParkPilot?','How do I get to Europa-Park by train?','Where can I store my luggage?','How does VirtualLine work?','Where can I hire a pushchair?']
const recentTitle=i=> i.title||i.last||'Park visit'
function Drawer({title,close,children}){
  const ref=useRef()
  useEffect(()=>{ref.current.showModal();return ()=>ref.current?.close()},[])
  return <dialog ref={ref} onCancel={close} onClick={e=>e.target===ref.current&&close()} aria-label={title}>
    <div className="sheet"><div className="spread"><h2>{title}</h2><button className="icon" aria-label="Close panel" onClick={close}><X/></button></div>{children}</div>
  </dialog>
}
function Archive({history,restore,remove,close,loading,error}){
  const [tab,select]=useState('recent')
  const [confirm,ask]=useState(null)
  const saved=tab==='saved'
  return <Drawer title="History" close={close}>
    <div className="tabs">{['recent','saved'].map(key=><button key={key} aria-pressed={key===tab} onClick={()=>{select(key);ask(null)}}>{key==='recent'?'Recent':'Saved'}</button>)}</div>
    {error&&<p role="alert">{error}</p>}
    {loading?<LoaderCircle className="spin"/>:history[tab]?.length?history[tab].map(item=>{
      const id=saved?item._id:item.session_id, p=item.itinerary
      const title=saved?(p?.stops?.slice(0,2).map(s=>s.attraction).join(' → ')||prettyDay(item.preferences.day))+(p?.stops?.length>2?' +'+(p.stops.length-2):''):recentTitle(item)
      return <div key={id} className="record">
        <button onClick={()=>restore(tab,id)}>{saved?<Bookmark/>:<MessageCircle/>}
          <span>{title}<small>{saved?prettyDay(p?.date||item.preferences.day,true)+' · '+(p?.start||'Park opening'):new Date(/Z$|[+-]\d\d:\d\d$/.test(item.updated_at)?item.updated_at:item.updated_at+'Z').toLocaleString('en-GB',{dateStyle:'medium',timeStyle:'short'})}</small></span></button>
        <button aria-label="Remove entry" className="icon" onClick={()=>ask(id)}><Trash2 size={17}/></button>
        {confirm===id&&<div className="confirm">Remove this {saved?'bookmark':'chat'}?<button className="outline" onClick={()=>ask(null)}>Cancel</button>
          <button className="danger" onClick={()=>{ask(null);remove(tab,id)}}>Remove</button></div>}
      </div>
    }):<p>{saved?'Your saved trips will appear here.':'Start a conversation to see it here.'}</p>}
  </Drawer>
}

function App(){
  const [rides,setRides]=useState([])
  const [input,setInput]=useState('')
  const [turns,setTurns]=useState([])
  const [session,setSession]=useState(null)
  const [pending,setPending]=useState(null)
  const [open,setOpen]=useState('')
  const [patch,edit]=useState({})
  const [panel,setPanel]=useState('')
  const [detail,setDetail]=useState(null)
  const [log,setLog]=useState({})
  const [loading,setLoading]=useState(false)
  const [error,setError]=useState('')
  const [retry,setRetry]=useState(null)
  const [mode,setMode]=useState('')
  const [showLatest,setShowLatest]=useState(false)
  const [saved,setSaved]=useState({})
  const scroller=useRef(), editor=useRef(), composer=useRef(),lock=useRef(false)
  const last=turns.at(-1)?.reply
  const lastPlan=turns.findLast(t=>t.reply.itinerary&&t.request.action!=='save')?.reply
  const current=lastPlan&&!last?.needs_update&&last?.preferences.day&&turns.findLast(t=>t.reply.tools_used.includes('plan_itinerary'))?.reply===lastPlan
  const prefs=last?.preferences||{}
  const p={...prefs,...patch}
  const dirty=Object.keys(patch).length>0
  const busy=!!pending||loading
  const home=!turns.length&&!pending
  const activeWait=mode==='Check waits'||last?.wait_request&&last.pending&&mode!=='Plan my day'
  const canBuild=dirty||mode||last?.needs_update
  const label=activeWait?'Check waits':lastPlan?'Update itinerary':'Build itinerary'
  const close=()=>{setPanel('');setDetail(null);setError('')}
  const focus=()=>setTimeout(()=>editor.current?.focus(),40)
  const view=d=>{setDetail(d);setPanel('detail')}
  const [location,setLocation]=useState(null)
  function locate(id){
    setLocation(id)
    setPanel('Explore rides')
  }
  function addRide(ride){
    const must=[...p.must||[],ride.id]
    close()
    setMode('Plan my day')
    setOpen('')
    apply({must,optional:(p.optional||[]).filter(k=>k!==ride.id),choose:false})
    focus()
  }
  const clear=()=>{
    if(busy)return
    close();setSession(null);setTurns([]);setInput('');edit({});setMode('');setRetry(null);setOpen('');setSaved({});focus()
  }
  function apply(changes){
    edit(old=>{
      const next={...old,...changes}
      if(changes.must){
        for(const key of ['exclude','completed'])next[key]=(p[key]||[]).filter(id=>!changes.must.includes(id))
      }
      return next
    })
    setError('');setRetry(null)
  }
  useEffect(()=>{api('rides').then(setRides).catch(()=>setError('Ride list unavailable. You can still ask a park question.'))},[])
  useEffect(()=>{
    if(!editor.current)return
    const el=editor.current
    el.style.height='auto';el.style.height=Math.min(124,el.scrollHeight)+'px'
  },[input,home])
  useEffect(()=>{
    const scroll=scroller.current
    if(!scroll)return
    const row=scroll.querySelector('.exchange:last-child')
    if(row)scroll.scrollTop=row.offsetTop-10
  },[pending,turns])
  useEffect(()=>{
    const onResize=()=>{
      const rect=composer.current?.getBoundingClientRect()
      if(rect)setShowLatest(rect.top>window.innerHeight*.50)
    }
    onResize();window.addEventListener('resize',onResize)
    return ()=>window.removeEventListener('resize',onResize)
  },[home,open,mode])
  async function post(body,title){
    if(lock.current)return
    lock.current=true
    const msg={...body,session_id:session,summary:true,request_id:body.request_id||crypto.randomUUID()}
    setPending({title});setRetry(null);setError('');setOpen('');setInput('');setMode('')
    try{
      const reply=await api('ask',msg)
      setSession(reply.session_id)
      setTurns(old=>[...old,{request:msg,reply,title}])
      if(reply.saved_trip_id)setSaved(old=>({...old,[JSON.stringify(reply.itinerary)]:reply.saved_trip_id}))
      edit({})
    }catch(e){
      setError(e.message);setInput(body.text||'');setRetry({body:msg,title})
    }finally{setPending(null);lock.current=false;focus()}
  }
  function submit(text=input){
    const q=text.trim()
    if(q)return post({action:'chat',text:q,controls:patch},q)
    if(activeWait){
      const ids=patch.must||last?.wait_request?.must||p.must||[]
      if(!ids.length){setOpen('must');return}
      const names=ids.map(id=>rides.find(r=>r.ride_id===id)?.attraction).filter(Boolean)
      if(!names.length){setError('Select a ride to check its wait.');return}
      const day=patch.day||last?.wait_request?.day||p.day
      const time=patch.start||last?.wait_request?.start||p.start
      const ask='How long is the wait for '+names.join(' and ')+(day?' on '+day:'')+(time?' at '+time:'')+'?'
      return post({action:'chat',text:ask},ask)
    }
    if(!canBuild&&!p.day){editor.current.focus();return}
    const choice=patch.must||p.must||[]
    const names=choice.map(id=>rides.find(r=>r.ride_id===id)?.attraction).filter(Boolean)
    const summary=[prettyDay(p.day,true),p.start==='opening'?'Park opening':p.start,p.full_day?'Full day':p.duration&&lengthLabel(p.duration),names.length?(p.only?'Only ':'Include ')+names.join(', '):p.choose?'Maximise rides':''].filter(Boolean)
    post({action:'update',controls:patch},[label,...summary].join(' · '))
  }
  function action(a){
    if(a==='Choose rides')return setOpen('must')
    if(['Tomorrow','Park opening','2 hours','4 hours','6 hours','Full day'].includes(a))return submit(a)
    if(['Maximise rides','Recommend for me'].includes(a))return post({action:'update',controls:{...patch,choose:true}},a)
    submit(a)
  }
  function choose(a){
    setOpen('')
    if(a==='Explore rides')return locate(null)
    if(a==='Park info')return setPanel(a)
    setMode(a)
    setOpen(a==='Plan my day'?'day':'must')
  }
  async function loadHistory(){
    setLoading(true);setError('');setPanel('history')
    try{setLog(await api('history'))}catch(e){setError(e.message)}finally{setLoading(false)}
  }
  async function restore(kind,id){
    setLoading(true)
    try{
      const record=await api('history/'+kind+'/'+id)
      if(kind==='saved'){view({...record,saved_trip_id:id});return}
      const rows=record.turns.filter(t=>t.request.action!=='draft')
      const marks=Object.fromEntries(rows.filter(t=>t.reply.saved_trip_id).map(t=>[JSON.stringify(t.reply.itinerary),t.reply.saved_trip_id]))
      setSaved(marks);setSession(id);setTurns(rows);edit({});setInput('');setRetry(null);setMode('');close()
    }catch(e){setError(e.message)}finally{setLoading(false)}
  }
  async function remove(kind,id){
    setLoading(true)
    try{
      await api('history/'+kind+'/'+id,null,'DELETE')
      if(kind==='recent'&&id===session){setTurns([]);setSession(null);edit({});setInput('');setRetry(null);setMode('')}
      setSaved(old=>Object.fromEntries(Object.entries(old).filter(([,x])=>x!==id)))
      await loadHistory()
    }catch(e){setError(e.message)}finally{setLoading(false)}
  }
  const save=()=>post({action:'save'},'Save trip')
  const submitKey=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();submit()}}
  const startersBar=<div className="shortcuts">{starters.map(([s,Icon])=><button key={s} disabled={busy} onClick={()=>choose(s)}><Icon size={19}/>{s}</button>)}</div>
  const visible=activeWait?{...p,...last?.wait_request,...patch,only:false,choose:false}:p
  const box=<div ref={composer} className={'composerWrap '+(showLatest?'up':'')}>
    {error&&panel!=='history'&&<div role="alert">{error} {retry&&<button onClick={()=>post(retry.body,retry.title)}>Retry</button>}</div>}
    <div className="composer">
      <Controls waiting={activeWait} open={open} setOpen={setOpen} p={visible} apply={apply} rides={rides} disabled={busy}/>
      <div className="writing"><textarea rows={1} ref={editor} maxLength={1000} aria-label="Message ParkPilot" placeholder={activeWait?'Ask about queue times or select rides above…':mode?'Describe your ideal day or use the options above…':'Ask about rides, queues or plan your visit…'} readOnly={busy}
        value={input} onKeyDown={submitKey} onChange={e=>{setInput(e.target.value);setError('');setRetry(null)}}/>
        <button className="send" aria-label={input.trim()?'Send message':canBuild?label:'Send message'} disabled={busy} onClick={()=>submit()}>{busy?<LoaderCircle className="spin"/>:<ArrowUp size={24}/>}</button>
      </div>
      {(dirty||mode||last?.needs_update&&!last.pending)&&<div className="applyBar">
        <button onClick={()=>{edit({});setOpen('');setMode('')}} disabled={busy}><Undo2 size={14}/>Cancel changes</button>
        <button className="primary" disabled={busy} onClick={()=>submit('')}>{label}<ChevronRight size={15}/></button>
      </div>}
    </div>
  </div>
  return <div className={'app '+(home?'home':'chat')}>
    <header><div className="brand"><Compass/><span>ParkPilot <i>AI</i></span></div>
      <nav><button disabled={busy} onClick={loadHistory}><History size={19}/>History</button><button className="primary" disabled={busy} onClick={clear}><Plus size={18}/>New chat</button></nav>
    </header>
    {home?<main className="welcome">
      <Panorama/>
      <section className="hero">
        <div className="eyebrow"><MapPin size={15}/> Rust, Germany</div>
        <h1>Explore <i>Europa-Park</i></h1>
        <p>Find rides, check estimated waits and plan your day.</p>
        {box}
        {startersBar}
      </section>
    </main>:<>
    <main className="thread" ref={scroller} aria-label="Conversation">
      <div className="messages">{turns.map(({request:q,reply:d,title},i)=>{
        const isPlan=d.itinerary&&q.action!=='save'
        const isLast=i===turns.length-1&&!busy
        const references=[...new Set((d.sources||[]).map(s=>Number(s.id.match(/^ride-(\d+)-/)?.[1])).filter(Boolean))]
        const marked=saved[JSON.stringify(d.itinerary)]
        return <article className="exchange" key={q.request_id||i}>
          <div className="bubble">{title||q.text||({update:'Update itinerary',save:'Save trip',new:'New chat'})[q.action]}</div>
          <div className="assistant"><div className="byline"><Compass/> ParkPilot AI</div>
            {isPlan?<Trip data={d}/>:<Cited text={d.answer} sources={d.sources}/>}
            {isLast&&!isPlan&&!d.pending&&references.length===1&&d.tools_used.includes('search_park')&&
              <button className="outline" onClick={()=>locate(references[0])}><MapPin size={16}/>Show on map</button>}
            {isLast&&d.tools_used.includes('ride_catalogue')&&<div className="suggestions">
              <button className="outline" onClick={()=>choose('Explore rides')}><RollerCoaster size={16}/>Explore rides</button>
            </div>}
            {isPlan&&<RouteButtons data={d} view={view} save={current&&d===lastPlan&&!dirty?save:null} saved={marked} busy={busy}/>}
            {!isPlan&&d.saved_trip_id&&<button className="outline" onClick={()=>view(d)}>View saved itinerary</button>}
            {isLast&&d.pending&&d.actions.length>0&&<div className="suggestions">{d.actions.filter(a=>!['View itinerary','Preview route','Save trip'].includes(a)).map(a=><button className="outline" key={a} onClick={()=>action(a)}>{a}</button>)}</div>}
            <Evidence data={d}/>
          </div>
        </article>
      })}
      {pending&&<article className="exchange"><div className="bubble">{pending.title}</div><div role="status" className="thinking"><Compass/> <LoaderCircle className="spin" size={17}/> {pending.title==='Save trip'?'Saving your trip…':'Working on your request…'}</div></article>}
      </div>
    </main>
    <footer>{current&&<div className="activePlan"><button onClick={()=>view(lastPlan)}><CalendarDays size={15}/> {dirty?'Previous itinerary':'Your itinerary'} · {lastPlan.itinerary.stops.length} {lastPlan.itinerary.stops.length===1?'stop':'stops'} <ChevronRight size={16}/></button>
      {!dirty&&(saved[JSON.stringify(lastPlan.itinerary)]?<span><Check size={15}/>Saved</span>:<button onClick={save} disabled={busy}><Bookmark size={15}/>Save trip</button>)}</div>}
      {box}<small>Times are local to Europa-Park. Queue forecasts are estimates.</small></footer></>}
    {panel==='history'&&<Archive history={log} restore={restore} remove={remove} loading={loading} close={close} error={error}/>}
    <React.Suspense fallback={<div role="status" className="thinking">Opening map…</div>}>
    {panel==='detail'&&<ParkMap data={detail} close={close} history={loadHistory}
      add={detail===lastPlan&&current&&!dirty?addRide:null}
      save={detail===lastPlan&&current&&!dirty&&!saved[JSON.stringify(detail.itinerary)]?()=>{close();save()}:null}/>}
    {panel==='Explore rides'&&<ParkMap close={close} prefs={p} add={addRide} location={location}/>} 
    </React.Suspense>
    {panel==='Park info'&&<Drawer title="Park information" close={close}>
      {topics.map(q=><button className="topic" key={q} onClick={()=>{close();submit(q)}}>{q}<ChevronRight size={17}/></button>)}
    </Drawer>}
  </div>
}
createRoot(document.getElementById('root')).render(<App/>)
