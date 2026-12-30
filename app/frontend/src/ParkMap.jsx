import React,{useEffect,useMemo,useRef,useState} from 'react'
import { ArrowLeft, Bookmark, Check, ExternalLink, Maximize, Minus, Plus, X, Play, Pause, RotateCcw, SkipBack, SkipForward } from 'lucide-react'
import { Entrance, Grounds, Marker, byId, rides, leg } from './MapLayer.jsx'
import { RideList, prettyDay } from './controls.jsx'
import { Trip, Evidence } from './Itinerary.jsx'
import { advance, currentLeg } from './playback.js'
import './map.css'

function buildLegs(plan){
  if(!plan?.stops?.length)return []
  let from=plan.origin_id
  return [...plan.stops,{ride_id:0,attraction:'Main entrance',arrival:plan.return_at,walk_min:plan.return_min,walk_m:plan.return_m}].map(stop=>{
    const path=leg(from,stop.ride_id)
    from=stop.ride_id
    if(path.length===1)path.push(path[0])
    return {...stop,line:path.map(pair=>pair.join(',')).join(' ')}
  })
}
function DayCard({ride:r,plan,v,selected,close,add}){
  const stop=plan?.stops[selected]
  const day=plan?.date||v.day
  const time=stop?.arrival||plan?.start||(v.start!=='opening'&&v.start)
  const [answer,setAnswer]=useState(null)
  const lookup=day&&time&&!stop&&add
  useEffect(()=>{
    if(!lookup)return
    const controller=new AbortController()
    fetch('/api/predict',{method:'POST',headers:{'Content-Type':'application/json'},signal:controller.signal,
      body:JSON.stringify({visit_date:day,arrival_times:[time],ride_ids:[r.id]})})
      .then(res=>res.ok?res.json():Promise.reject()).then(data=>setAnswer(data.predictions[0]))
      .catch(()=>{if(!controller.signal.aborted)setAnswer({status:'Wait estimate unavailable'})})
    return ()=>controller.abort()
  },[r.id,day,time,!!lookup])
  const wait=stop?.predicted_wait??answer?.estimated_wait_minutes
  const duration=r.seconds?[Math.floor(r.seconds/60)?Math.floor(r.seconds/60)+' min':'',r.seconds%60?r.seconds%60+' s':''].join(' ').trim():'Not listed'
  const needsAdult=(v.age!=null&&v.age<r.adultAge)||(v.height!=null&&v.height<r.adultHeight)
  const reason=(v.height!=null&&v.height<r.height&&'Below the minimum height')||
    (v.age!=null&&v.age<r.age&&'Below the minimum age')||(r.max&&v.height>r.max&&'Above the maximum height')||
    (needsAdult&&v.alone&&'An adult must accompany this rider')||
    (v.water_free&&[6,30,79,89,90].includes(r.id)&&'Water rides excluded')||
    (v.exclude?.includes(r.id)&&'Excluded from this visit')||(v.completed?.includes(r.id)&&'Already visited')||
    (day&&r.last&&day>r.last&&'Past last regular day')||
    (r.seasonal&&day&&['12','01'].includes(day.slice(5,7))&&'Outside water ride season')||
    (answer&&answer.status!=='Ready'&&answer.status)||''
  return <div className="mapCard">
    <button aria-label="Close ride card" className="icon" onClick={close}><X size={18}/></button>
    <small>{r.area}</small><h3>{r.title}</h3>
    <div className="specs">
      <div>Ride time<b>{duration}</b></div>
      <div>Min. height<b>{r.height?r.height+' cm':'Not listed'}</b></div>
      <div>Min. age<b>{r.age?r.age+' years':'Not listed'}</b></div>
    </div>
    {!stop&&plan?.omitted?.find(o=>o.ride_id===r.id)&&!reason&&<div className="blocked">{plan.omitted.find(o=>o.ride_id===r.id).reason}</div>}
    {reason?<div className="blocked">{reason}</div>:<>
      {needsAdult&&<div>An adult must ride too.</div>}
      {r.seasonal&&!day&&<div>Summer and Halloween only.</div>}
      {r.last&&!day&&<div>Last regular day · {prettyDay(r.last,true)}</div>}
      {wait!=null?<div className="estimate">{prettyDay(day,true)} at {time} · ~{wait} min queue</div>:lookup?<div>Checking wait…</div>:<div>{day?'No wait estimate for this stop.':'Choose a date and time for a wait estimate.'}</div>}
    </>}
    <div className="spread"><a href={r.url} target="_blank" rel="noreferrer">View details <ExternalLink size={13}/></a>
      {stop||v.must?.includes(r.id)&&!plan?<span><Check size={13}/> {stop?'In itinerary':'Selected'}</span>:add&&<button className="primary" disabled={!!reason||!!lookup&&!answer||v.must?.includes(r.id)} onClick={()=>add(r)}>Add to itinerary</button>}
    </div>
  </div>
}

function Player({legs,index,setIndex,playing,setPlaying,speed,setSpeed,position,exit}){
  const stop=legs[index]
  if(!stop)return null
  const finished=position>=legs.length
  return <>
    <div className="previewInfo"><small>{stop.ride_id?'Stop '+(index+1)+' of '+(legs.length-1):'Return walk'}</small>
      <strong>{stop.attraction}</strong>
      <div>{stop.walk_m} m · {stop.walk_min} min walk · {stop.arrival}{stop.ride_id?' · ~'+stop.queue_min+' min queue':''}</div>
    </div>
    <div className="playbar">
      <button aria-label="Previous leg" onClick={()=>setIndex(Math.max(0,index-1))}><SkipBack size={17}/></button>
      <button className="primary" aria-label={playing?'Pause':'Play'} onClick={()=>{if(finished)setIndex(0);setPlaying(!playing)}}>{playing?<Pause size={17}/>:finished?<RotateCcw size={17}/>:<Play size={17}/>}</button>
      <button aria-label="Next leg" onClick={()=>setIndex(Math.min(legs.length-1,index+1))}><SkipForward size={17}/></button>
      <input aria-label="Route progress" type="range" min="0" max={legs.length} step="0.001" value={position} onChange={e=>setIndex(e.target.valueAsNumber)}/>
      <button onClick={()=>setSpeed(speed===4?1:speed*2)}>{speed}×</button>
      <button onClick={exit} aria-label="Exit preview"><X size={19}/></button>
    </div>
  </>
}
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v))
const home={x:838,y:520,k:1}
function Canvas({plan,legs,preview,exit,focus,choose,add,v}){
  const surface=useRef(),path=useRef(),dot=useRef(),touches=useRef(new Map()),drag=useRef(false)
  const [view,move]=useState(home),[size,resize]=useState([800,800])
  const [position,seek]=useState(0),[playing,play]=useState(true),[speed,rate]=useState(1)
  const [width,height]=size
  const top=preview&&width<820?122:0, bottom=preview?86:0
  const zoom=Math.min(width/638,Math.max(160,height-top-bottom)/1030)*view.k
  const w=width/zoom,h=height/zoom
  const selected=focus?.index??-1
  const frameState=preview?currentLeg(position,legs.length):null
  const index=frameState?.index??selected
  const fraction=frameState?.fraction??1
  const active=legs[index]
  const select=(r)=>{
    if(drag.current||preview)return
    const i=legs.findIndex(s=>s.ride_id===r.id)
    choose(r,i)
    if(i>=0)document.querySelectorAll('.mapPanel .stop')[i]?.scrollIntoView({block:'nearest'})
  }
  useEffect(()=>{
    const observer=new ResizeObserver(([entry])=>{const {width,height}=entry.contentRect;if(width&&height)resize([width,height])})
    observer.observe(surface.current)
    return ()=>observer.disconnect()
  },[])
  useEffect(()=>{
    if(!preview){seek(0);play(true);return}
    if(!playing||!legs.length)return
    let frame,last
    function tick(now){
      const previous=last
      last=now
      if(previous!=null)seek(n=>advance(n,previous,now,speed,legs.length))
      frame=requestAnimationFrame(tick)
    }
    frame=requestAnimationFrame(tick)
    return ()=>cancelAnimationFrame(frame)
  },[playing,speed,preview,legs])
  useEffect(()=>{if(position>=legs.length&&preview)play(false)},[position,legs.length,preview])
  useEffect(()=>{
    if(!path.current||!dot.current)return
    const xy=path.current.getPointAtLength(path.current.getTotalLength()*fraction)
    dot.current.setAttribute('cx',xy.x);dot.current.setAttribute('cy',xy.y)
  },[index,fraction,preview])
  useEffect(()=>{
    if(preview){move(home);return}
    if(!focus)return
    const r=focus.ride
    const k=Math.max(view.k,width<680?2.9:1.9)
    const z=zoom*k/view.k
    move({x:(r?.x||881)-(r&&width>680?112:0)/z,y:(r?.y||134)+(r&&width<=680?94:0)/z,k})
  },[focus,preview,width,height])
  function magnify(factor,x=width/2,y=height/2){
    const k=clamp(view.k*factor,1,6)
    if(k===1){move(home);return}
    const d=(1-view.k/k)/zoom
    move({x:clamp(view.x+(x-width/2)*d,510,1140),y:clamp(view.y+(y-height/2)*d,30,1000),k})
  }
  function pointerDown(e){
    if(e.button!==0)return
    if(!touches.current.size)drag.current=false
    touches.current.set(e.pointerId,[e.clientX,e.clientY])
    e.target.setPointerCapture(e.pointerId)
  }
  function pointerMove(e){
    const points=touches.current,old=points.get(e.pointerId)
    if(!old)return
    const dx=e.clientX-old[0],dy=e.clientY-old[1]
    if(!drag.current&&Math.abs(dx)+Math.abs(dy)<4)return
    drag.current=true
    if(points.size===2){
      const [x,y]=[...points.values()].find(p=>p!==old)
      const box=surface.current.getBoundingClientRect()
      magnify(Math.hypot(x-e.clientX,y-e.clientY)/Math.max(1,Math.hypot(x-old[0],y-old[1])),(x+e.clientX)/2-box.left,(y+e.clientY)/2-box.top)
    }else move({x:clamp(view.x-dx/zoom,510,1140),y:clamp(view.y-dy/zoom,30,1000),k:view.k})
    points.set(e.pointerId,[e.clientX,e.clientY])
  }
  const release=e=>{touches.current.delete(e.pointerId);if(!touches.current.size)setTimeout(()=>{drag.current=false},25)}
  const numbers=new Map()
  legs.forEach((s,i)=>{if(!numbers.has(s.ride_id)||i===index)numbers.set(s.ride_id,i+1)})
  return <section className="cartography" ref={surface} aria-label="Europa-Park map">
    <svg className="parkArt" viewBox={[view.x-w/2,view.y-h/2+(bottom-top)/2/zoom,w,h].join(' ')} onPointerDown={pointerDown} onPointerMove={pointerMove}
       onPointerUp={release} onPointerCancel={release} onWheel={e=>{const b=surface.current.getBoundingClientRect();magnify(Math.exp(-e.deltaY*.0017),e.clientX-b.left,e.clientY-b.top)}}>
      <Grounds/>
      <g fill="none" strokeLinecap="round" strokeLinejoin="round" pointerEvents="none">
        {legs.map((l,i)=><polyline key={i} points={l.line} vectorEffect="non-scaling-stroke" stroke="white" strokeWidth="7"/>)}
        {legs.map((l,i)=><polyline key={i} points={l.line} vectorEffect="non-scaling-stroke" stroke={preview&&i>=index?'#91a59a':'#126653'} strokeWidth="4"/>)}
        {active&&<polyline ref={path} points={active.line} pathLength="1" strokeDasharray={fraction+' 2'} stroke="#ed6025" strokeWidth={5/zoom}/>}
      </g>
      <Entrance/>
      {rides.map(r=><Marker key={r.id} ride={r} number={numbers.get(r.id)} zoom={zoom} active={preview?r.id===active?.ride_id:r.id===focus?.ride?.id} onSelect={select}/>)}
      {preview&&<circle ref={dot} r={7/zoom} fill="#f3631d" stroke="white" strokeWidth={3/zoom}/>}
    </svg>
    <div className="north" aria-label="North is up">N<svg width="20" height="24" viewBox="0 0 20 24"><path d="M10 0L1 23L10 17L19 23Z" fill="#174a3d"/><path d="M10 0V17L19 23Z" fill="#d57f41"/></svg></div>
    <div className="mapTools">
      <button aria-label="Zoom in" onClick={()=>magnify(1.45)}><Plus/></button>
      <button aria-label="Zoom out" onClick={()=>magnify(1/1.45)}><Minus/></button>
      <button aria-label="Fit park" onClick={()=>{move(home);choose(null,-1)}}><Maximize/></button>
    </div>
    {!preview&&focus?.ride&&<DayCard key={focus.ride.id+'-'+selected} ride={focus.ride} plan={plan} v={v} selected={selected} add={add} close={()=>choose(null,-1)}/>}
    {preview&&<Player legs={legs} index={index} position={position} setIndex={n=>seek(clamp(n,0,legs.length))} playing={playing} setPlaying={play} speed={speed} setSpeed={rate} exit={exit}/>}
    <div className="credits">Illustrated map · <a target="_blank" rel="noreferrer" href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a></div>
  </section>
}

export default function ParkMap({data,prefs,add,close,save,history,location}){
  const ref=useRef(),[focus,setFocus]=useState(()=>location?{ride:byId.get(location),index:-1}:null),[preview,setPreview]=useState(false)
  const plan=data?.itinerary
  const legs=useMemo(()=>buildLegs(plan),[plan])
  const choose=(ride,index)=>setFocus(ride||index>=0?{ride,index}:null)
  const openStop=i=>choose(byId.get(legs[i].ride_id),i)
  useEffect(()=>{const dialog=ref.current;dialog.showModal();return ()=>dialog.close()},[])
  return <dialog className={'mapPage'+(preview?' playing':'')} ref={ref} aria-label={plan?'Itinerary map':'Explore rides'} onCancel={e=>{e.preventDefault();preview?setPreview(false):close()}}>
    <div className="mapTop">
      <button onClick={close}><ArrowLeft size={17}/>Back to chat</button>
      <b>Europa-Park <span>· Rust, Germany</span></b>
      {plan?<button className="primary" disabled={!legs.length} onClick={()=>{setFocus(null);setPreview(!preview)}}>{preview?<><X size={17}/>Exit preview</>:<><Play size={15} fill="currentColor"/>Preview route</>}</button>:<button aria-label="Close panel" onClick={close}><X size={18}/></button>}
    </div>
    {!preview&&<aside className="mapPanel">
      {plan?<><div className="spread"><h2>{data.saved_trip_id?'Saved itinerary':'Your itinerary'}</h2>
        {save&&<button className="outline" onClick={save}><Bookmark size={16}/>Save trip</button>}
        {data.saved_trip_id&&<button className="outline" onClick={history}>History</button>}</div>
        <Trip data={data} full onStop={openStop} selected={focus?.index}/><Evidence data={data}/>
      </>:<><h2>Explore rides</h2><p>Find any of the {rides.length} rides by name or themed area.</p>
        <RideList rides={rides} onSelect={r=>choose(r,-1)}/></>}
    </aside>}
    <Canvas key="park" plan={plan} legs={legs} preview={preview} exit={()=>setPreview(false)} focus={focus} choose={choose} add={add} v={data?.preferences||prefs}/>
  </dialog>
}
