import React from 'react'
import { BookOpen, ExternalLink, Wrench, Footprints, Flag, Bookmark, Check, ListOrdered } from 'lucide-react'
import {prettyDay,lengthLabel} from './controls.jsx'

export function Cited({text='',sources=[]}){
  return <div className="prose">{text.split(/(\[[\w-]+\])/g).map((k,i)=>{
    const n=sources.findIndex(s=>'['+s.id+']'===k)
    return n<0?k:<a className="cite" key={i} href={sources[n].url} target="_blank" rel="noreferrer" title={sources[n].title}>{n+1}</a>
  })}</div>
}
export function Evidence({data}){
  const {sources=[],tools_used:tools=[],agent_calls:calls=[]}=data
  const titles={ride_catalogue:'Ride directory',search_park:'Park guides',predict_wait:'Queue prediction',plan_itinerary:'Itinerary planner',save_trip:'Save to MongoDB'}
  return <div className="evidence">
    {sources.length>0&&<details><summary><BookOpen/>Sources ({sources.length})</summary>{sources.map((s,i)=><div className="source" key={s.id}>
      <a href={s.url} rel="noreferrer" target="_blank">{i+1}. {s.title} <ExternalLink size={14}/></a><small>{s.passage}</small></div>)}</details>}
    {tools.length>0&&<details><summary><Wrench/>Tools used</summary><div className="tools">
      {tools.map((t,i)=><div key={i}>{titles[t]||t} <code>{t}</code></div>)}
      {calls.length>0&&<small>Agent calls · {calls.join(' → ')}</small>}
      {data.narration&&<small>Summary · Calculated trip details</small>}
    </div></details>}
  </div>
}

export function Timeline({p,prefs={},full=false,onStop,selected}){
  const target=i=>onStop?{role:'button',tabIndex:0,'aria-pressed':i===selected,onClick:()=>onStop(i),
    onKeyDown:e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();onStop(i)}}}:{}
  const many=!full&&p.stops.length>6
  const chosen=[...prefs.must||[],...prefs.optional||[]]
  return <div className="timeline">
    {many&&<small>Selected stops are shown below. Choose View itinerary for all {p.stops.length} stops and times.</small>}
    {p.stops.map((s,i)=>{
      if(many&&i>=2&&!chosen.includes(s.ride_id)&&!s.adult_required&&!s.estimated_duration&&!s.break_before)return null
      return <div className={'stop '+(i===selected?'chosen':'')} key={i} {...target(i)}>
        <span className="number">{i+1}</span><div>
        {s.break_before>0&&<small>Take a {s.break_before} min break before walking here.</small>}
        <strong>{s.attraction}</strong>
        <div>{s.walk_min>0?'Walk '+s.walk_min+' min'+(full?' ('+s.walk_m+' m)':'')+' · ':''}Queue ~{s.queue_min} min · Visit {s.visit_min} min</div>
        {full&&<small>Forecast at {s.slot} · {s.predicted_wait} min</small>}
        {s.adult_required&&<small className="notice">An adult must ride too.</small>}
        {s.estimated_duration&&<small>Includes a 5 min estimate for the ride.</small>}
        </div>
        <span className="stopClock">{s.arrival}<small>to {s.finish}</small></span>
      </div>
    })}
    {many&&<details className="order" open><summary>All {p.stops.length} stops in order</summary><p>{p.stops.map(s=>s.attraction).join(' → ')}</p></details>}
    <div className={'stop return '+(selected===p.stops.length?'chosen':'')} {...target(p.stops.length)}><Flag size={18}/><div><strong>Back to the entrance</strong><div>{p.return_min} min walk · {p.return_m} m</div></div><b>{p.return_at}</b></div>
  </div>
}
export function Trip({data,full=false,onStop,selected}){
  const {itinerary:p,preferences:v={},context_lines:context=[],sources}=data
  const stops=p.stops.length
  const planned=p.available_min-p.spare_min-p.reserve_min
  const timed=v.duration||v.end||v.full_day||v.morning
  const goal=p.target_count
  const details=[['Walking',p.walking_min],['Queues',p.queue_min],['Visits',p.visits_min],...(p.rest_min?[['Breaks',p.rest_min]]:[]),['Buffer',p.reserve_min],['Spare',p.spare_min]]
  return <div className="trip">
    {context.map((s,i)=><Cited key={i} text={s} sources={sources}/>)}
    {!full&&<p className="lead">{data.intro||'Start with '+p.stops[0].attraction+'. Allow '+lengthLabel(planned)+' for '+stops+(stops===1?' ride':' rides')+' and the return walk.'}</p>}
    <div className="tripHead"><b>{prettyDay(p.date,true)} · {p.start} – {p.return_at}</b><span>{stops} {stops===1?'stop':'stops'}</span></div>
    <small>{p.origin} · {p.hours} · Park time</small>
    {p.missing_indicators?.length>0&&<small>Some holiday dates are unknown, so these estimates are less certain.</small>}
    {p.requested_minutes>p.available_min&&<p className="notice">I used {p.deadline} as the latest return. This leaves {p.available_min} min within the supported operating hours.</p>}
    {p.requested>0&&<p className="matched">{p.matched} of {p.requested} requested {p.requested===1?'visit':'visits'} included{stops>p.matched?' · '+(stops-p.matched)+' added to fit your time':''}</p>}
    {goal>stops&&<p className="notice">I could fit {stops} of your {goal} stops within {p.available_min} minutes, including the walk back and the buffer.</p>}
    <Timeline p={p} prefs={v} full={full} onStop={onStop} selected={selected}/>
    <div className="totals">{details.map(([l,n])=><div key={l}><strong>{n} <em>min</em></strong><small>{l}</small></div>)}</div>
    {p.omitted?.length>0&&<div className="notice">{p.omitted.map((o,i)=><p key={i}>Skipped <b>{o.attraction}</b> — {o.reason}.</p>)}</div>}
    {timed?<p>{v.only?'I kept to your selected rides.':p.reason} {p.spare_min? 'You have '+lengthLabel(p.spare_min)+' free before '+p.deadline+', after allowing for delays.':'The remaining time is reserved for delays.'}</p>:
      <p>The visit takes about {lengthLabel(planned)}. The spare time shown runs to {p.deadline}, after the buffer.</p>}
    <small className="forecast"><Footprints size={15}/>The order accounts for walking and estimated queues at arrival. Actual waits may vary.</small>
    {p.omitted?.some(s=>s.reason.includes('slot'))&&v.morning&&<p>{data.answer?.split('\n').find(l=>l.includes('after noon'))} Would you like to extend the visit into the afternoon?</p>}
    {!timed&&!v.only&&!v.count&&!full&&<p>Would you like to add more rides? Tell me when you need to leave.</p>}
  </div>
}
export function RouteButtons({data,view,save,saved,busy}){
  return <div className="routeButtons"><button className="primary" onClick={()=>view(data)}><ListOrdered size={17}/>View itinerary</button>
    {(saved||save)&&<button disabled={!!saved||busy} className="outline" onClick={save}>{saved?<Check size={16}/>:<Bookmark size={16}/>}{saved?'Trip saved':'Save trip'}</button>}</div>
}
