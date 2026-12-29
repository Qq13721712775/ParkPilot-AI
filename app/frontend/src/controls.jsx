import React, { useState, useRef, useEffect } from 'react'
import {CalendarDays, ChevronDown, ChevronLeft, ChevronRight, Clock3, Hourglass, RollerCoaster, Search, X, Check} from 'lucide-react'

export const prettyDay=(day, short=false)=>day && new Date(day+'T12:00Z').toLocaleDateString('en-GB',{day:'numeric',month:short?'short':'long',year:'numeric',timeZone:'UTC'})
const parkDay=()=>new Date().toLocaleDateString('sv-SE',{timeZone:'Europe/Berlin'})
const iso=date=>date.toISOString().slice(0,10)
export const lengthLabel=n=>[n>=60? Math.floor(n/60)+(n>=120?' hours':' hour'):'', n%60?n%60+' min':''].filter(Boolean).join(' ')
const controls=[['day','Date',CalendarDays],['start','Start time',Clock3],['duration','Duration',Hourglass],['must','Rides',RollerCoaster]]
function Calendar({selected,apply}){
  const today=parkDay()
  const [month,setMonth]=useState((selected||today).slice(0,7))
  const first=new Date(month+'-01T12:00Z')
  const date=i=>new Date(Date.UTC(first.getUTCFullYear(),first.getUTCMonth(),1+i))
  function move(n){
    const d=new Date(first)
    d.setUTCMonth(d.getUTCMonth()+n)
    setMonth(iso(d).slice(0,7))
  }
  return <>
    <div className="presets"><button onClick={()=>apply({day:today})}>Today</button>
      <button onClick={()=>apply({day:iso(new Date(Date.parse(today)+86400000))})}>Tomorrow</button></div>
    <div className="spread month"><button aria-label="Previous month" onClick={()=>move(-1)} disabled={month<='2024-01'}><ChevronLeft/></button>
      <b>{first.toLocaleDateString('en-GB',{month:'long',year:'numeric',timeZone:'UTC'})}</b>
      <button aria-label="Next month" onClick={()=>move(1)}><ChevronRight/></button></div>
    <div className="dates">{['Mo','Tu','We','Th','Fr','Sa','Su'].map(d=><span key={d}>{d}</span>)}
      {Array.from({length:(first.getUTCDay()+6)%7},(_,i)=><i key={i}/>)}
      {Array.from({length:31},(_,i)=>iso(date(i))).filter(d=>d.startsWith(month)).map(d=>
        <button key={d} aria-label={prettyDay(d)} className={d===selected?'picked':d===today?'today':''} onClick={()=>apply({day:d})}>{Number(d.slice(-2))}</button>)}</div>
    <input type="date" min="2024-01-01" aria-label="Visit date" value={selected||''} onChange={e=>{
      if(e.target.value>='2024-01-01' && e.target.value.length===10)apply({day:e.target.value})
    }}/>
  </>
}

function TimeField({p,apply,clock}){
  const [value,setValue]=useState(clock?(p.start==='opening'?'':p.start||''):p.duration||'')
  const valid=clock ? !!value : Number.isInteger(+value)&&+value>0&&+value<=1440
  const pick=duration=>apply({duration,full_day:false,end:null,morning:false})
  const done=()=>clock?apply({start:value,full_day:false}):pick(+value)
  return <>
    <div className="presets">{clock?<button onClick={()=>apply({start:'opening'})}>Park opening</button>:
      <>{[120,240,360].map(n=><button key={n} onClick={()=>pick(n)}>{lengthLabel(n)}</button>)}
        <button onClick={()=>apply({full_day:true,start:'opening',duration:null,end:null,morning:false})}>Full day</button></>}
    </div>
    <label className="field">{clock?'Local time in Rust, Germany':'Custom duration in minutes'}
      <input type={clock?'time':'number'} min={clock?undefined:1} max={clock?undefined:1440} placeholder="Minutes" value={value}
        onKeyDown={e=>{if (e.key==='Enter'&&valid) done()}} onChange={e=>setValue(e.target.value)}/></label>
    <button className="primary wide" disabled={!valid} onClick={done}>Apply</button>
  </>
}
export function RideList({rides,selected,onSelect}){
  const [query,setQuery]=useState('')
  const filtered=rides.filter(r=>(r.attraction+' '+r.area).toLowerCase().includes(query.toLowerCase().trim()))
  return <>
    <label className="search"><Search size={17}/><input placeholder="Search rides or areas" aria-label="Search rides" value={query} onChange={e=>setQuery(e.target.value)}/></label>
    <div className="rideList">{filtered.map(r=><button key={r.ride_id} className="ride" role={selected?'checkbox':undefined} aria-checked={selected?.includes(r.ride_id)} onClick={()=>onSelect(r)}>
      {selected && <span className="box">{selected.includes(r.ride_id)&&<Check size={15}/>}</span>}
      <span>{r.attraction}<small>{r.area}</small></span>{!selected&&<ChevronRight size={16}/>}</button>)}
      {!filtered.length&&<p>{rides.length?'No rides matched. Try another name.':'The ride directory is unavailable.'}</p>}</div>
  </>
}
function ChooseRides({p,rides,apply,waiting}){
  const [list,setList]=useState(p.must||[])
  const [only,setOnly]=useState(p.only||false)
  const toggle=({ride_id:id})=>setList(list.includes(id)?list.filter(k=>k!==id):[...list,id])
  return <>
    <RideList rides={rides} selected={list} onSelect={toggle}/>
    {!waiting&&<div className="modes">{['Include these and add more','Only visit selected rides'].map((label,i)=>
      <label key={i}><input type="radio" checked={only===!!i} onChange={()=>setOnly(!!i)}/>{label}</label>)}</div>}
    <button className="primary wide" disabled={(waiting||only)&&!list.length} onClick={()=>apply(waiting?{must:list}:{must:list,only,choose:!list.length,optional:only?[]:(p.optional||[]).filter(k=>!list.includes(k))})}>
      {list.length?'Apply · '+list.length+' selected':waiting?'Select a ride':'Maximise rides'}</button>
  </>
}
export function Controls({p,apply,rides,open,setOpen,disabled,waiting}){
  const ref=useRef()
  useEffect(()=>{
    const away=e=>{if(!ref.current?.contains(e.target))setOpen('')}
    const escape=e=>{if(e.key==='Escape')setOpen('')}
    document.addEventListener('pointerdown',away)
    document.addEventListener('keydown',escape)
    return ()=>{document.removeEventListener('pointerdown',away);document.removeEventListener('keydown',escape)}
  },[])
  const labels={day:prettyDay(p.day,true),start:p.start==='opening'?'Park opening':p.start,
    duration:p.full_day?'Full day':p.duration?lengthLabel(p.duration):p.end?'Until '+p.end:p.morning?'Morning':'',
    must:p.must?.length?(p.only?'Only ':'')+p.must.length+(p.must.length===1?' ride':' rides'):p.choose?'Maximise rides':''}
  const clear={day:{day:null},start:{start:null,full_day:false},duration:{duration:null,end:null,full_day:false,morning:false},must:{must:[],optional:[],choose:false,only:false}}
  const choose=patch=>{apply(patch);setOpen('')}
  return <div className="controls" ref={ref}>
    {controls.filter(([key])=>!waiting||key!=='duration').map(([key,label,Icon])=><div className="control" key={key}>
      <button className={'chip '+(labels[key]?'active':'')} disabled={disabled} aria-label={label+(labels[key]?' · '+labels[key]:'')} aria-expanded={open===key}
        onClick={()=>setOpen(open===key?'':key)}><Icon size={17}/><span>{labels[key]||label}</span><ChevronDown size={14}/></button>
      {open===key&&<div role="dialog" aria-label={label} className={'popup '+key}>
        <div className="spread"><b>{key==='must'?'Select rides':label}</b><button className="icon" aria-label="Close" onClick={()=>setOpen('')}><X size={18}/></button></div>
        {key==='must'?<ChooseRides waiting={waiting} p={p} rides={rides} apply={choose}/>:key==='day'?<Calendar selected={p.day} apply={choose}/>:<TimeField p={p} apply={choose} clock={key==='start'}/>}
        <button className="clear" onClick={()=>choose(clear[key])}>Clear {label.toLowerCase()}</button>
      </div>}
    </div>)}
  </div>
}
