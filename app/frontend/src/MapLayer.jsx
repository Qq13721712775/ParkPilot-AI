import React from 'react'
import { RollerCoaster, Waves, Ship, Tractor, Car, TrainFront, TowerControl, FerrisWheel, Sparkles, Trophy, Castle, Plane, Anchor, Fan, Sailboat, Rocket, Star, TreePine, Flag } from 'lucide-react'
import park from './park.json'

// Label positions in local metres. Small leader lines join displaced labels to the attraction.
const layout={
  84:[972,84,'Voletarium',Plane], 58:[650,224,'Pegasus'], 70:[778,202,'Silver Star'],
  13:[873,209,'Castello',Castle], 85:[964,224,'Volo da Vinci',Fan],
  27:[785,270,'Eurosat'], 26:[879,296,'Euro-Tower',TowerControl], 34:[991,302,'Jim Button',TrainFront],
  45:[805,337,'Madame F.',Sparkles], 46:[731,320,'Matterhorn'],
  17:[1071,375,'Dancing Dingie',Ship],52:[972,375,'Tractor Fun',Tractor],
  89:[644,382,'Poseidon',Waves], 76:[859,387,'Swiss Bob'], 7:[756,405,'Atlantis',Anchor],
  9:[1016,444,'Ba-a-a'], 5:[866,485,'Football',Trophy],86:[666,485,'Voltron'],
  25:[721,558,'Euro-Mir'],32:[794,625,'GRAND PRIX',Car],
  61:[1078,622,'Poppy Towers',Rocket],2:[1033,697,'ARTHUR',Star],
  35:[889,713,'Josefina',Sailboat],60:[741,699,'Pirates',Ship],
  74:[770,766,'Snorri',Sparkles],79:[906,792,'Tirol',Waves],93:[589,773,'blue fire'],
  30:[691,827,'Fjord-Rafting',Waves],82:[784,842,'Vindjammer',Ship],81:[1040,829,'Vienna Swing',FerrisWheel],
  4:[949,870,'Enzian'],6:[862,916,'Atlantica',Waves],38:[987,961,'Kolumbus',Sailboat],
  87:[585,940,'WODAN'],90:[706,922,'Whales',Waves]
}
export const rides=park.rides.map(r=>{
  const [x,y,short,Icon=RollerCoaster]=layout[r.id]
  const color=Icon===RollerCoaster?'#be5831':Icon===Waves?'#167b9e':[Sailboat,Ship,Anchor].includes(Icon)?'#396996':[Sparkles,Castle,Star,Rocket].includes(Icon)?'#80548e':'#277854'
  return {...r,x,y,short,Icon,color,attraction:r.title,ride_id:r.id}
})
export const byId=new Map(rides.map(r=>[r.id,r]))
export function leg(from,to){
  if(from===to)return [byId.get(to)?.location||park.gate]
  const ids=park.paths[[Math.min(from,to),Math.max(from,to)].join('-')]
  return (from<to?ids:ids.slice().reverse()).map(i=>park.points[i])
}
const trees=Array.from({length:490},(_,i)=>[350+(i*127.7)%965,(i*47.721)%1030,6+(i%9)])
export const Grounds=React.memo(function Grounds(){
  const {water,river,grove,roofs,walk}=park.layers
  return <g className="terrain" pointerEvents="none">
    <defs>
      <pattern id="meadow" width="33" height="43" patternUnits="userSpaceOnUse">
        <path d="M9 11l-1-3m1 3l2-2m14 19l2-3" stroke="#7faf78" strokeWidth="1.3" opacity=".32"/>
      </pattern>
    </defs>
    <path d="M-200 -500H1900V1550H-200Z" fill="url(#meadow)"/>
    <path d={grove} fill="#b2d19f"/>
    <path d={water} fill="#8ccdd0" stroke="#6ebdbd" strokeWidth="2"/>
    <path d={river} stroke="#8ccdd0" strokeWidth="11" fill="none"/>
    <path d={roofs} fill="#e7d8b9" stroke="#d3c9a7" strokeWidth="1.6"/>
    {trees.filter(([x,y])=>x<540||x>1130||y<42||y>998||x<640&&y<180||x>1060&&y>870).map(([x,y,s],i)=>
      <g transform={'translate('+x+' '+y+')'} key={i}><TreePine size={s*1.75} stroke="#70a475" fill={i%2?'#96bf83':'#87b47d'} strokeWidth={1}/></g>)}
    <g fill="none" strokeLinecap="round" strokeLinejoin="round">
      <path d={walk} stroke="#c8c9a5" strokeWidth="10"/>
      <path d={walk} stroke="#fff9e9" strokeWidth="7"/>
    </g>
    {[[650,160,'GREECE'],[612,671,'SCANDINAVIA'],[914,440,'ENGLAND'],[954,525,'IRELAND'],[630,887,'ICELAND'],[1010,764,'AUSTRIA'],[885,585,'LUXEMBOURG']].map(([x,y,n])=>
      <text key={n} x={x} y={y} className="district">{n}</text>)}
  </g>
})

export function Marker({ride,number,active,onSelect,zoom}){
  const {x,y,location:[a,b],short,title,Icon,color,id}=ride
  const labelled=zoom>1.1||active||number||[2,6,25,26,27,30,32,60,70,84,86,87,93].includes(id)
  const size=Math.max(.29,Math.min(1.13,1.24/zoom))
  return <g className={'mapPin'+(active?' selected':'')} transform={'translate('+x+' '+y+')'}
      role="button" aria-label={title} tabIndex={0} onClick={()=>onSelect(ride)}
      onKeyDown={e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();onSelect(ride)}}}>
    <title>{title}</title>
    <path d={'M0 0L'+(a-x)+' '+(b-y)} stroke={number?'#095643':'#768c70'} strokeWidth={number?2:1.2}/>
    <circle cx={a-x} cy={b-y} r={3} fill={number?'#095643':'#71816b'} stroke="white" strokeWidth={1}/>
    <g transform={'scale('+size+')'}>
      {active&&<circle r="27" fill="#ffce72" opacity=".82"/>}
      <circle className="pinDot" r={number?20:17} fill={number?'#09503f':color} stroke="white" strokeWidth="3"/>
      {number?<text y="6.5" fill="white" fontSize="19" fontWeight="800">{number}</text>:<Icon x="-11" y="-11" size={22} color="white" strokeWidth={2}/>}
      {labelled&&<text className="pinName" y={number?37:34}>{short}</text>}
    </g>
  </g>
}
export function Entrance(){
  return <g transform={'translate('+park.gate.join(' ')+')'} pointerEvents="none">
    <circle r="16" fill="#294f3f" stroke="white" strokeWidth="3"/><Flag x="-9" y="-9" size={18} color="white"/>
    <text className="pinName" x="-24" y="5" style={{textAnchor:'end'}}>Main entrance</text>
  </g>
}
