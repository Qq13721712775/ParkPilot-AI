import React from 'react'

// Layered scenery for the welcome page. All shapes share a single horizon.
const series = (n, fn) => Array.from({length:n},(_,i)=>fn(i))
const wave = i => (Math.sin(i*14.827)*18327.69 % 1 + 1)%1
function Woods({y,fill,step,height}) {
  return <g fill={fill}>{series(Math.floor(1500/step),i=>{
    const x=step*i-25, ground=y+55*Math.sin(x/465)+13*Math.sin(x/67)
    const h=height*(.25+.75*wave(x))
    return <use key={i} href={i%4 ? '#fir':'#tree'} transform={'translate('+x+' '+ground+') scale('+h/90+')'}/>
  })}</g>
}
function Coaster() {
  const peak = x=> 269-197*Math.exp(-((x-159)**2)/7600)-75*Math.exp(-((x-375)**2)/2800)
  const line=series(481,i=>(i?'L':'M')+i+' '+peak(i)).join(' ')
  return <g fill="none" stroke="#507c70">
    {series(21,i=>{
      const x=i*23,y=peak(x),dy=peak(x+23)
      return <g key={x}><path strokeWidth="3.3" d={`M${x} ${y+7}V340`}/>
        <path opacity=".85" strokeWidth="1.3" d={`M${x} ${y+11}L${x+23} ${dy+48}M${x} ${y+48}L${x+23} ${dy+11}`}/>
        {series(Math.max(0,Math.floor((285-y)/48)),j=><path key={j} opacity=".78" strokeWidth="1.5" d={`M${x} ${y+49+j*48}h23l-23 45 23 0-23-45`}/>)}
      </g>
    })}
    <path d={line} strokeWidth="4"/><path d={line} transform="translate(0 8)" strokeWidth="2.7"/>
    {series(69,i=><path key={i} d={`M${i*7} ${peak(i*7)}v8`} strokeWidth="1.6"/>)}
    {series(5,i=>{
      let x=181+12*i
      return <g key={i} transform={`translate(${x} ${peak(x)-4}) rotate(${Math.atan((peak(x+2)-peak(x-2))/4)*57.3})`}>
        <path stroke="#234f46" strokeWidth="3" d="M-3-1v-9M3-1v-8"/>
        <circle fill="#254f46" stroke="none" cx="-3" cy="-12" r="2.5"/><circle fill="#254f46" stroke="none" cx="3" cy="-11" r="2.4"/>
        <path d="M-7-6H7L6 1H-6Z" stroke="#fff6de" fill="#c76032"/>
      </g>
    })}
  </g>
}
function Dome(){
  return <g transform="translate(1221 265)">
    <circle r="100" fill="url(#dome)" stroke="#5c9586" strokeWidth="2"/>
    <g clipPath="url(#sphere)" fill="none" stroke="#71a297" strokeWidth="1.25">
      {series(9,i=><path key={i} d={`M-105 ${-100+i*25}q105 ${i*4-18} 210 0`}/>)}
      {[-1,1].map(sign=><g key={sign} transform={`scale(${sign},1)`}>
        {series(15,i=><path key={i} d={`M${i*30-210} -110l126 220`}/>)}
      </g>)}
    </g>
  </g>
}
function Tower(){
  return <g transform="translate(1344 0)" fill="#3b7569">
    <path d="M-8 270L-4 60H4L8 270Z"/><path d="M-2 65H1L-1 237H-4Z" fill="#a6bfb0"/>
    <path d="M-5 73H5V39H-5ZM-2 39V16H1V39Z"/><path d="M1 17q8 6 21 1l-1 10q-12 4-20-2" fill="#d3783e"/>
    <path d="M-30 58Q0 37 30 58L27 72L12 77L8 83H-8L-12 77L-27 72Z"/>
    <path d="M-29 59H29L27 68H-27Z" fill="#ffe9b2"/>
    {series(9,i=><path stroke="#3b7569" strokeWidth="2" key={i} d={`M${i*6-24} 58v10`}/>)}
    <path d="M-24 73H24" stroke="#dae2cb" strokeWidth="2"/>
  </g>
}
function Balloon({x,y,s}) {
  return <g transform={`translate(${x} ${y}) scale(${s})`}>
    <path fill="#dd8551" d="M-6 22C-13 12-23 5-23-8a23 22 0 1 1 46 0C23 5 12 13 6 22Z"/>
    <path fill="#ffe5b9" d="M-5 22C-19 0-17-27 0-30C-6-26-7-4-2 22ZM5 22C19 0 17-27 0-30C6-26 7-4 2 22Z"/>
    <path d="M-6 22l2 9h8l2-9" fill="none" stroke="#966544"/><path fill="#925833" d="M-5 29h10l-1 6h-8Z"/>
  </g>
}
export default function Panorama(){
  return <svg aria-hidden="true" className="scenery" viewBox="0 0 1440 390" preserveAspectRatio="none">
    <defs>
      <path id="fir" d="M0-94L-12-58L-6-61L-19-36L-9-40L-25-11L-3-16V4H3V-16L25-11L9-40L19-36L6-61L12-58Z"/>
      <path id="tree" d="M-3 0V-14C-34-12-30-41-18-43Q-21-70 0-68Q21-69 19-43C40-31 24-11 3-14V0Z"/>
      <clipPath id="sphere"><circle r="100"/></clipPath>
      <linearGradient id="dome" x1="0" x2="1" y2=".55"><stop stopColor="#f7f5df"/><stop offset="1" stopColor="#acd2bb"/></linearGradient>
      <linearGradient id="ground" x1="0" y1="0" x2="0" y2="1"><stop stopColor="#478272"/><stop offset="1" stopColor="#174d45"/></linearGradient>
      <path id="bird" d="M0 0Q10-3 16 6Q20-4 33-5Q22-1 17 10Q12 3 0 0Z"/>
    </defs>
    <circle cx="1140" cy="158" r="74" fill="#f6d894"/>
    <g fill="#648e7b"><use href="#bird" x="302" y="69"/><use href="#bird" transform="translate(347 42) scale(.74)"/>
      <use href="#bird" transform="translate(1077 86) scale(.71)"/><use href="#bird" transform="translate(1049 70) scale(.47)"/></g>
    <Balloon x={1250} y={20} s={.95}/><Balloon x={91} y={36} s={.58}/>
    <path fill="#e3ebd8" d="M0 149L130 115L319 226Q446 157 521 204L689 258Q800 238 907 219L1010 168L1108 206L1285 136L1440 81V390H0Z"/>
    <path fill="#c9dec8" d="M0 94L150 147L322 235L508 216L760 290L940 217L972 225L1060 179L1193 221L1314 163L1440 136V390H0Z"/>
    <Woods y={275} fill="#a4c6ad" height={110} step={12}/>
    <path fill="#a4c6ad" d="M0 257Q190 263 410 301T890 305Q1040 248 1163 256L1440 217V390H0Z"/>
    <Tower/><Dome/><Coaster/>
    <g fill="#719e89">{series(12,i=>{
      const x=780+i*29,y=274+18*wave(i)-i*3
      return <path key={i} d={`M${x} ${y}l15 -${i===7?61:21} 15 ${i===7?61:21}v50h-30Z`}/>
    })}</g>
    <Woods y={313} fill="#659882" height={100} step={14}/>
    <path fill="#659882" d="M0 279Q160 297 374 321T790 346L1035 281L1252 270L1440 242V390H0Z"/>
    <Woods y={348} fill="#417864" height={122} step={17}/>
    <path fill="url(#ground)" d="M0 299Q88 272 315 343Q533 407 794 343T1440 273V390H0Z"/>
    <g fill="#184f44">{series(36,i=>{
      const x=i<18?i*25:1440-(i-18)*23
      return <use key={i} href={i%3?'#fir':'#tree'} transform={`translate(${x} 391) scale(${(1.3+wave(i)*1.75)/(1+(i%18)*.14)})`}/>
    })}</g>
    <path fill="#174b40" d="M0 274Q108 323 189 337T435 390H0ZM1440 288Q1290 342 1205 349L1000 390H1440Z"/>
  </svg>
}
