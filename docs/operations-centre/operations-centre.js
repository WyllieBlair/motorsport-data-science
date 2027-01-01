import {COST,LEVELS,RULES,SHIFT,answer,clock,debrief,describe,named,queue,reasons,runShift,search,standIn,ticketFor} from './engine.js';
import {ENTRIES} from './attacks.js';
import {TEAMS,machine,machines,people,person} from './company.js';

const $=id=>document.getElementById(id),FIRST='1031',KEEP='operations-centre';
const model=await fetch('model.json').then(r=>r.json());
let s,w,list; // the shift's state, the world it leads to, and the alerts so far

// Build elements from text only, so nothing in a log can turn into markup.
const el=(tag,props={},...kids)=>{
  const {data,...rest}=props,node=Object.assign(document.createElement(tag),rest);
  for(const [k,v] of Object.entries(data??{}))node.setAttribute(k,v);
  node.append(...kids.filter(k=>k!==null&&k!==undefined&&k!==false));
  return node;
};
const button=(text,act,className='oc-small')=>{const b=el('button',{type:'button',className},text);b.addEventListener('click',act);return b};
const plural=(n,one,many=`${one}s`)=>`${n} ${n===1?one:many}`;
const nameOf=id=>person[id]?.name??id;
const TABS=['case','logs','map'],SEVERITY=['','Low','Medium','High'];
const isOff=(kind,id)=>w.off(kind,id,s.now)!==null;

function start(seed,busy=false,guided=false){
  s={seed,busy,tips:guided,now:0,actions:[],verdicts:{},opened:[],calls:{},searches:[],open:null,news:'Your shift has started.'};
  for(const id of ['start','debrief','wrap'])$(id).hidden=true;
  $('desk').hidden=false;$('results').replaceChildren();$('query').value='';
  history.replaceState(null,'',`#shift=${encodeURIComponent(seed)}${busy?'&busy':''}`);
  replay();tab('case');
  // The shift opens on its first alert, so there is something to read straight away.
  const first=w.alerts[0];
  if(first&&first.t>0){s.now=first.t+.01;s.news='Your shift has started, and the first alert is in.'}
  render();
  $('desk').scrollIntoView();
}
const options=()=>({noise:s.busy?2:1});
function replay(){w=runShift(s.seed,s.actions,options())}
const visible=()=>w.alerts.filter(a=>a.t<=s.now);
// Spend minutes of the shift, and say what came in meanwhile.
function advance(minutes,quiet=false){
  const before=visible().length;
  s.now=Math.min(SHIFT,s.now+minutes);
  const fresh=visible().length-before;
  if(!quiet&&fresh)s.news+=` ${plural(fresh,'new alert')} came in meanwhile.`;
}
function save(){try{sessionStorage.setItem(KEEP,JSON.stringify(s))}catch{}}

function open(id){
  if(!s.opened.includes(id)){s.opened.push(id);s.news='';advance(COST.open)}
  s.open=id;render();show('alert','alert-title');
}
// One tool shows at a time under the alerts.
function tab(name){
  for(const t of TABS){const on=t===name,b=$(`tab-${t}`);b.setAttribute('aria-selected',on);b.tabIndex=on?0:-1;$(`panel-${t}`).hidden=!on}
}
function judge(real){
  const a=current();
  s.verdicts[a.id]=real;
  s.news=real?`Added to your case: ${RULES[a.rule].name.toLowerCase()}.`:`Closed as a false alarm: ${RULES[a.rule].name.toLowerCase()}.`;
  if(!real)s.open=null;
  render();
  if(!real)show('queue','queue-title');
}
function call(a){
  const said=answer(a,w);
  s.calls[a.id]={text:said.text,who:said.who};s.news=`You called ${nameOf(said.who)}.`;
  advance(COST.call);render();$('call-answer')?.focus({preventScroll:true});
}
const VERB={machine:['Take offline','Put back online'],person:['Lock the account','Unlock the account'],address:['Block it','Unblock it']};
const PAST={machine:['took','offline'],person:['locked',''],address:['blocked','']};
const phrase=a=>`${a.undo?VERB[a.kind][1].toLowerCase().replace(/ (the account|it)$/,''):PAST[a.kind][0]} ${a.id} ${a.undo?'':PAST[a.kind][1]}`.replace(/^put back online (.+)/,'put $1 back online').trim();
function act(kind,id){
  const undo=isOff(kind,id);
  s.news='';advance(COST.act);
  s.actions.push({t:s.now,kind,id,...(undo?{undo:true}:{})});
  const did=phrase(s.actions.at(-1));
  s.news=`Done: you ${did}.${s.news}`;
  replay();render();
}
function look(query,go=true){
  const q=query.trim();
  if(!q)return;
  $('query').value=q;
  if(!s.searches.includes(q)){s.searches.push(q);s.news=`You searched for ${q}.`;advance(COST.search)}
  s.query=q;tab('logs');render();
  if(go)show('tab-logs','tab-logs');
}
function show(id,focus){
  $(focus).focus({preventScroll:true});
  const box=$(id).closest('.oc-box')??$(id);
  if(id==='tab-logs'||innerWidth<=1000||box.getBoundingClientRect().top<0)box.scrollIntoView({block:'start'});
}
const current=()=>visible().find(a=>a.id===s.open)??null;

// ---- What can be switched off, with what that costs
function impact(kind,id){
  if(kind==='address')return 'Nobody here can reach it, and its emails are removed';
  if(kind==='person')return person[id].service?`Stops ${person[id].name.toLowerCase()}, which about ${person[id].staff} people rely on`:'Stops one person working, and ends their logins';
  const m=machine[id];
  return m.owner?'Stops one person working':`Stops about ${plural(m.staff,'person','people')} working`;
}
function switches(items){
  return el('ul',{className:'oc-off'},...items.map(([kind,id])=>{
    const off=isOff(kind,id);
    return el('li',{},el('div',{},button(id,()=>look(`${kind}:${id}`),'oc-link'),el('small',{},off?`Switched off at ${clock(w.off(kind,id,s.now))}`:impact(kind,id))),
      button(VERB[kind][off?1:0],()=>act(kind,id)));
  }));
}
const unique=items=>[...new Map(items.map(i=>[i.join('|'),i])).values()];
const cased=()=>visible().filter(a=>s.verdicts[a.id]===true);

// ---- Facts about anything named in an alert or a search
function about(kind,id){
  if(kind==='address'){
    const a=w.addresses[id];
    return a?a.days===0?'First seen by this company today':`Known for ${plural(a.days,'day')}${a.used?`, ${a.used}`:''}`:'Nothing known about it';
  }
  if(kind==='machine')return machine[id].job;
  const p=person[id],note=w.notes[id];
  return p.service?`${p.name}, a program's account`:`${p.name}, ${p.team}, uses ${p.machine}.${note?` ${note}`:''}`;
}
function facts(a){
  const rows=[],past=w.history[`${a.rule}|${a[RULES[a.rule].about]}`]??0,ticket=ticketFor(a,w);
  const label={address:'Address',machine:'Machine',person:'Person'};
  for(const [kind,id] of unique([...named(a),...(['newSender'].includes(a.rule)?[['person',a.person]]:[])]))
    rows.push(el('dt',{},label[kind]),el('dd',{},button(id,()=>look(`${kind}:${id}`),'oc-link'),el('br'),about(kind,id)));
  if(a.logins?.length)rows.push(el('dt',{},'Logins at risk'),el('dd',{},a.logins.join(', ')));
  rows.push(el('dt',{},'Seen before'),el('dd',{},past?`${plural(past,'time')} here in the last 30 days, all harmless`:'Never here in the last 30 days'));
  rows.push(el('dt',{},'IT ticket'),el('dd',{},ticket?`${clock(Math.max(ticket.t,0))}: ${ticket.text}`:'None that fits'));
  return el('dl',{className:'oc-facts'},...rows);
}
const lines=(events,max=60)=>el('ol',{className:'oc-lines',data:{tabindex:'0','aria-label':'Log entries'}},...events.slice(0,max).map(e=>el('li',{},el('time',{},clock(e.t)),el('span',{},describe(e)))));

// ---- Drawing
function render(){
  list=queue(w,s.now,model,$('order').value);
  const todo=list.filter(a=>!(a.id in s.verdicts)),done=list.filter(a=>a.id in s.verdicts),mine=cased();
  $('clock').textContent=clock(s.now);$('waiting').textContent=todo.length;$('cased').textContent=mine.length;$('tab-case').textContent=mine.length?`Your case (${mine.length})`:'Your case';
  const offline=stopped();$('stopped').textContent=offline;
  $('news').textContent=s.news;
  $('queue').replaceChildren(...todo.map(a=>row(a)));
  $('empty').hidden=todo.length>0;
  $('done').hidden=!done.length;$('done-title').textContent=`Already judged (${done.length})`;
  $('closed').replaceChildren(...done.map(a=>row(a)));
  drawAlert(mine);drawCase(mine);drawResults();if(!$('panel-map').hidden)drawMap(todo,mine);
  $('tip-text').textContent=tip(todo,mine);$('tip-text').hidden=!s.tips;$('tip-toggle').textContent=s.tips?'Hide tips':'Show tips';
  $('wait').disabled=s.now>=SHIFT;
  if(s.now>=SHIFT&&$('wrap').hidden)finish();
  save();
}
function row(a){
  const what=[a.address&&['spray','webProbe','newSender','beacon','upload'].includes(a.rule)?a.address:null,['spray','webProbe'].includes(a.rule)?null:a.machine??a.person].filter(Boolean).join(', ');
  const b=button('',()=>open(a.id),'');
  b.append(el('b',{},RULES[a.rule].name),el('small',{},`${clock(a.t)}, ${SEVERITY[RULES[a.rule].severity].toLowerCase()} severity${what?`, ${what}`:''}`));
  if(a.id in s.verdicts)b.append(el('span',{className:'oc-chance'},s.verdicts[a.id]?'In case':'Closed'));
  else{
    const pct=Math.min(99,Math.max(1,Math.round(a.score*100)));
    const c=el('span',{className:'oc-chance',title:'How likely the ranking thinks this is real'},`${pct}%`,el('i'));
    c.style.setProperty('--at',`${pct}%`);b.append(c);
    if(s.opened.includes(a.id))b.querySelector('small').append(', opened');
  }
  if(a.id===s.open)b.setAttribute('aria-current','true');
  return el('li',{},b);
}
function drawAlert(mine){
  const a=current(),body=$('alert-body');
  if(!a){$('alert-title').textContent='No alert open';body.replaceChildren(el('p',{},'Pick one from the list. Reading an alert properly takes 8 minutes of your shift.'));return}
  const rule=RULES[a.rule],why=reasons(a,model),verdict=s.verdicts[a.id],said=s.calls[a.id];
  $('alert-title').textContent=rule.name;
  const near=visible().filter(b=>b!==a&&named(b).some(([k,id])=>named(a).some(([l,i])=>k===l&&i===id)));
  const kids=[el('p',{className:'oc-tags'},el('span',{},`${SEVERITY[rule.severity]} severity`),el('span',{},'ATT&CK ',el('a',{href:`https://attack.mitre.org/techniques/${rule.technique[0].replace('.','/')}/`},`${rule.technique[0]} ${rule.technique[1]}`))),
    el('p',{className:'oc-says'},rule.says(a)),el('p',{},el('strong',{},'How to judge it: '),rule.judge),facts(a),
    el('h3',{},'What the log says'),lines([...a.events].reverse(),30)];
  if(near.length)kids.push(el('h3',{},'Other alerts with the same names'),el('ul',{className:'oc-off'},...near.map(b=>el('li',{},el('div',{},button(`${clock(b.t)} ${RULES[b.rule].name}`,()=>open(b.id),'oc-link')),el('small',{},b.id in s.verdicts?s.verdicts[b.id]?'In your case':'Closed':'Not judged')))));
  kids.push(el('h3',{},`Why the ranking says ${Math.min(99,Math.max(1,Math.round(a.score*100)))}%`),
    why.length?el('ul',{},...why.map(f=>el('li',{},`${f.text}: ${f.up?'more':'less'} likely to be real`))):el('p',{},'Nothing about it stands out either way.'));
  if(said)kids.push(el('p',{className:'oc-answer',id:'call-answer',tabIndex:-1},el('strong',{},`${nameOf(said.who)} says: `),said.text));
  const calls=person[a.person]?.service||!a.person||machine[a.machine]?.team==='Servers'?'IT':nameOf(a.person);
  const bar=el('div',{className:'oc-verdict'});
  if(!said&&!['spray','webProbe'].includes(a.rule))bar.append(button(`Call ${calls} (10 min)`,()=>call(a),'button quiet'));
  if(verdict!==true)bar.append(button('It is real, add to my case',()=>judge(true),'button'));
  if(verdict!==false)bar.append(button('False alarm, close it',()=>judge(false),'button quiet'));
  kids.push(bar);
  if(verdict===true)kids.push(el('h3',{},'Switch off what the attacker is using'),el('p',{},'Each one takes 5 minutes.'),switches(unique(named(a))));
  body.replaceChildren(...kids);
}
function drawCase(mine){
  if(!mine.length&&!s.actions.length){$('case').replaceChildren(el('p',{},'Empty so far. Alerts you decide are real are collected here, along with everything they name.'));return}
  const items=unique([...mine].sort((a,b)=>a.t-b.t).flatMap(named).concat(s.actions.map(a=>[a.kind,a.id])));
  $('case').replaceChildren(el('div',{className:'oc-two'},
    el('div',{},el('h3',{},'What you know, in order'),el('ol',{className:'oc-lines'},...[...mine].sort((a,b)=>a.t-b.t).map(a=>el('li',{},el('time',{},clock(a.t)),el('span',{},RULES[a.rule].says(a)))))),
    el('div',{},el('h3',{},'What the case names'),switches(items))));
}
function drawResults(){
  if(!s.query){$('results').replaceChildren();return}
  const found=search(w,s.query,s.now),kids=[],[,kind,id]=s.query.match(/^(machine|person|address):(\S+)$/)??[];
  const known=kind&&(kind==='address'?w.addresses[id]:(kind==='machine'?machine:person)[id]);
  if(known){
    kids.push(el('h3',{},id),el('p',{},about(kind,id)));
    if(kind==='address'){
      const hosts=[...new Set(found.filter(e=>e.type==='network').map(e=>e.machine))],who=[...new Set(found.filter(e=>e.type!=='network'&&e.person).map(e=>e.person))];
      const links=(names,k)=>names.slice(0,12).flatMap((n,i)=>[i?', ':'',button(n,()=>look(`${k}:${n}`),'oc-link')]).concat(names.length>12?` and ${names.length-12} more`:'');
      if(hosts.length)kids.push(el('p',{},`Contacted by ${plural(hosts.length,'machine')}: `,...links(hosts,'machine')));
      if(who.length)kids.push(el('p',{},`Seen with ${plural(who.length,'account')}: `,...links(who,'person')));
    }
    kids.push(switches([[kind,id]]));
  }
  kids.push(el('p',{},found.length?`${plural(found.length,'entry','entries')}, newest first${found.length>100?'. Showing the first 100, so add another word to narrow it down':''}.`:'Nothing in today’s logs matches.'));
  if(found.length)kids.push(lines(found,100));
  $('results').replaceChildren(...kids);
}
function stopped(){
  const owners=new Map;
  for(const kind of ['machine','person'])for(const id of new Set(s.actions.filter(a=>a.kind===kind).map(a=>a.id)))if(isOff(kind,id)){
    const x=kind==='person'?person[id]:machine[id],key=kind==='person'?(x.service?x.machine:id):x.owner??id;
    owners.set(key,Math.max(owners.get(key)??0,x.staff??1));
  }
  return Math.min(people.length,[...owners.values()].reduce((a,b)=>a+b,0));
}

// ---- A map of every machine, by team, with lines to the outside addresses in the case
const NS='http://www.w3.org/2000/svg';
const shape=(tag,attrs,text)=>{const n=document.createElementNS(NS,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);if(text)n.textContent=text;return n};
function drawMap(todo,mine){
  const svg=$('map'),width=Math.max(280,Math.round(svg.parentElement.clientWidth-40)),size=20,gap=5,at={},parts=[];
  let x=0,y=0,tall=0;
  for(const [team,cols] of [...Object.entries(TEAMS).map(([t,[,n]])=>[t,Math.ceil(n/3)]),['Servers',8]]){
    const mineTeam=machines.filter(m=>m.team===team),big=team==='Servers',perRow=big?(width<640?2:8):Math.max(cols,3),cell=big?Math.min(112,width/perRow-gap):size;
    const wide=Math.max(perRow*(cell+gap),team.length*9.5),rows=Math.ceil(mineTeam.length/perRow);
    if(x+wide>width||big){x=0;y+=tall+22;tall=0}
    parts.push(shape('text',{x,y:y+14},team));
    mineTeam.forEach((m,i)=>{
      const mx=x+(i%perRow)*(cell+gap),my=y+24+Math.floor(i/perRow)*((big?34:size)+gap);
      at[m.id]=[mx+cell/2,my+(big?34:size)];
      const names=a=>named(a).some(([k,id])=>k==='machine'&&id===m.id);
      const state=isOff('machine',m.id)?'off':mine.some(names)?'cased':todo.some(names)?'waiting':'';
      const box=shape('rect',{x:mx,y:my,width:cell,height:big?34:size,class:`m ${state}`});
      box.append(shape('title',{},`${m.id}, ${m.job}`));box.addEventListener('click',()=>look(`machine:${m.id}`));
      parts.push(box);
      if(big){const t=shape('text',{x:mx+cell/2,y:my+22,'text-anchor':'middle','pointer-events':'none'},m.id);if(state==='waiting')t.style.fill='var(--bg)';parts.push(t)}
    });
    tall=Math.max(tall,24+rows*((big?34:size)+gap));x+=wide+14;
  }
  y+=tall+46;
  const outside=[...new Set(mine.map(a=>a.address).filter(Boolean))],per=width<640?1:3,cw=width/per;
  if(outside.length){
    parts.push(shape('text',{x:0,y:y+4},'Outside addresses in your case'));y+=16;
    outside.forEach((id,i)=>{
      const bx=(i%per)*cw,by=y+Math.floor(i/per)*44;
      parts.push(shape('rect',{x:bx+1,y:by,width:cw-12,height:34,class:'away'}),shape('text',{x:bx+12,y:by+22},id.length>cw/9?`${id.slice(0,Math.floor(cw/9))}…`:id));
      at[id]=[bx+cw*.8,by];
    });
    y+=Math.ceil(outside.length/per)*44;
  }
  const lines=[];
  for(const a of mine){
    if(a.address&&a.machine)lines.push([a.machine,a.address,isOff('address',a.address)||isOff('machine',a.machine)]);
    if(a.events[0].from)lines.push([a.events[0].from,a.machine,isOff('machine',a.machine)||isOff('machine',a.events[0].from)]);
  }
  for(const [from,to,cut] of lines)if(at[from]&&at[to]){const [ax,ay]=at[from],[bx,by]=at[to],mid=(ay+by)/2;parts.push(shape('path',{d:`M${ax},${ay} C${ax},${mid} ${bx},${mid} ${bx},${by}`,class:`line${cut?' cut':''}`,'pointer-events':'none'}))}
  svg.setAttribute('viewBox',`0 0 ${width} ${y}`);svg.replaceChildren(...parts);
  const off=machines.filter(m=>isOff('machine',m.id)).length;
  $('map-text').textContent=`${machines.length} machines, ${off} switched off. Click one to search its logs. Lines appear once your case has an address or a machine controlling another.`;
}

// ---- Tips use only what is on the screen, never the answer
function tip(todo,mine){
  const a=current(),off=(k,id)=>isOff(k,id);
  if(a&&!(a.id in s.verdicts)){
    if(!s.calls[a.id]&&Object.keys(s.verdicts).length<2)return 'Check three things: has it happened here before, does an IT ticket explain it, and do other alerts name the same machine or person? If you are still unsure, call the person. Then decide.';
    return 'Decide: a false alarm, or real? Several alerts pointing at the same machine or person are worth more than any one of them.';
  }
  const loose=unique(mine.flatMap(named)).filter(([k,id])=>!off(k,id));
  if(mine.length&&!s.actions.length)return `You have a real one. Every minute counts now, so switch off what the attacker is using. Start with ${loose.find(([k])=>k!=='address')?.[1]??loose[0]?.[1]}.`;
  const unsearched=unique(mine.flatMap(named)).find(([k,id])=>k==='address'&&!s.searches.includes(`${k}:${id}`));
  if(unsearched)return `Find out who else is affected. Search for ${unsearched[1]} by clicking its name in your case, and look for other machines or accounts.`;
  const next=todo[0];
  if(loose.length&&s.actions.length)return `Your case still names ${plural(loose.length,'thing')} that ${loose.length===1?'is':'are'} switched on: ${loose.slice(0,3).map(l=>l[1]).join(', ')}. Decide whether the attacker can still use ${loose.length===1?'it':'them'}. Some may be innocent, and switching those off stops people working.`;
  if(next&&next.score>.3)return `Open the top alert, “${RULES[next.rule].name.toLowerCase()}”. The ranking puts it first, but it can be wrong.`;
  if(next&&!mine.length)return `Nothing looks urgent. Open the top alert to practise, or wait for the next one. Low scores are nearly always false alarms, so you don't need to open them all.`;
  if(mine.length)return 'Wait for the next alert to see whether the attacker is still active. If a few quiet hours pass, end the shift.';
  return 'Wait for the next alert.';
}

// ---- The end of the shift
function finish(){
  $('wrap').hidden=false;
  $('back').hidden=s.now>=SHIFT;
  $('guess-entry').replaceChildren(el('option',{value:''},'Not sure'),...Object.entries(ENTRIES).map(([value,text])=>el('option',{value},text)));
  const options=unique(cased().flatMap(named)).filter(([k])=>k!=='address').map(([,id])=>id);
  $('guess-first').replaceChildren(el('option',{value:''},'Not sure'),...options.map(id=>el('option',{value:id},id)));
  $('wrap').scrollIntoView({block:'center'});$('wrap-title').focus({preventScroll:true});
}
let report='';
function end(){
  const guess={entry:$('guess-entry').value,first:$('guess-first').value};
  $('desk').hidden=true;$('debrief').hidden=false;
  try{sessionStorage.removeItem(KEEP)}catch{}
  const d=debrief(s.seed,s.actions,options()),late=t=>t>s.now,stages=d.w.stages,entry=stages[0]?.t;
  const endedEarly=s.now<SHIFT-5,firstReal=s.opened.map(id=>d.w.alerts.find(a=>a.id===id)).findIndex(a=>a?.bad);
  let title,text;
  if(!d.w.story){
    title=s.actions.some(a=>!a.undo)?'There was no break-in':'A quiet shift, and you kept it that way';
    text=`Nobody attacked Marlowbrook Supply today. ${d.lost.needless>.05?`Switching things off cost ${d.lost.needless.toFixed(1)} hours of other people's work.`:'You switched nothing off that mattered, which is the right result and a hard one to be sure of.'}`;
  }else if(d.shutOut!==null&&d.reached<d.unwatched){
    title=d.reached<4?`You shut them out at ${clock(d.shutOut)}, before any data left`:`You shut them out at ${clock(d.shutOut)}, after they had taken data`;
    text=d.w.about.summary;
  }else if(d.left.length&&d.reached<d.unwatched&&d.left.every(id=>person[id])&&d.w.story!=='mailbox'&&d.w.story!=='leaver'){
    title=`You stopped them${d.reached<4?' before any data left':''}, but left a stolen account working`;
    text=`${d.w.about.summary} The password for ${d.left.join(' and ')} is still in the attacker's hands, so they could come back.`;
  }else if(d.left.length){
    title=d.reached>=5?'They did what they came for':'They still had a way in when you left';
    text=`${d.w.about.summary} When the shift ended, the attacker could still use ${d.left.slice(0,4).join(', ')}.`;
  }else{
    title=d.reached>=5?'They did what they came for':'They ran out of ways in';
    text=d.w.about.summary;
  }
  if(endedEarly&&d.w.story&&d.left.length)text+=` You left at ${clock(s.now)}, so the rest of the day ran without you.`;
  $('d-title').textContent=title;$('d-text').textContent=text;
  const judged=Object.entries(s.verdicts).map(([id,real])=>[d.w.alerts.find(a=>a.id===id),real]).filter(([a])=>a),right=judged.filter(([a,real])=>a.bad===real).length;
  const number=(big,small)=>el('p',{},el('b',{},big),small);
  $('d-numbers').replaceChildren(
    number(d.w.story?firstReal<0?'Never':plural(firstReal+1,'alert'):'None',d.w.story?firstReal<0?'opened a real alert':'opened to reach the first real one':'of the alerts were real'),
    number(d.w.story?d.shutOut===null?'No':`${Math.max(1,Math.round(d.shutOut-entry))} min`:'n/a',d.w.story?d.shutOut===null?'did not shut the attacker out':'from the attacker\'s first step to shutting them out':'nobody to shut out'),
    number(`${right} of ${judged.length}`,'alerts judged correctly'),
    number(`${d.lost.needless.toFixed(1)} hours`,'of work lost by people the attacker never touched'));
  const ladder=(name,x)=>{const got=new Set(x.stages.map(g=>g.level));return el('tr',{},el('th',{scope:'row'},name),...LEVELS.map((_,i)=>el('td',{className:got.has(i)?'hit':'safe'},got.has(i)?clock(x.stages.find(g=>g.level===i).t):'No')))};
  $('d-ladder').replaceChildren(el('thead',{},el('tr',{},el('th',{},''),...LEVELS.map(l=>el('th',{},l)))),el('tbody',{},ladder('Your shift',d.w),ladder('With nobody watching',d.alone)));
  const key=x=>`${x.level}|${x.text}`,had=new Set(stages.map(key));
  const story=[...stages.map(x=>({t:x.t,who:'The attacker',text:x.text})),...s.actions.map(a=>({t:a.t,who:'You',cls:'you',text:`${phrase(a)[0].toUpperCase()}${phrase(a).slice(1)}.${d.w.touched.has(a.id)||a.undo?'':' The attacker was not using it.'}`})),
    ...d.alone.stages.filter(x=>!had.has(key(x))&&!stages.some(y=>y.level>=x.level&&Math.abs(y.t-x.t)<1)).map(x=>({t:x.t,who:'Prevented',cls:'stopped',text:x.text}))].sort((a,b)=>a.t-b.t);
  $('d-story').replaceChildren(...(story.length?story:[{t:s.now,who:'You',cls:'you',text:'Ended the shift.'}]).map(x=>el('li',{className:x.cls??''},el('time',{},clock(x.t)),el('strong',{},x.who),el('span',{},x.text))));
  const truth={entry:d.w.about?.entry??'none',first:d.w.about?.first??null},same=x=>x===truth.first||machine[x]?.owner===truth.first||person[x]?.machine===truth.first;
  $('d-guess').replaceChildren(el('p',{},`How they got in: ${guess.entry?`you said “${ENTRIES[guess.entry].toLowerCase()}”. ${guess.entry===truth.entry?'That is right.':`It was “${ENTRIES[truth.entry].toLowerCase()}”.`}`:`it was “${ENTRIES[truth.entry].toLowerCase()}”.`}`),
    truth.first&&el('p',{},`Where it started: ${guess.first?`you said ${guess.first}. ${same(guess.first)?'That is right.':`It was ${truth.first}.`}`:`it was ${truth.first}.`}`));
  const wrong=judged.filter(([a,real])=>a.bad!==real),missed=d.w.alerts.filter(a=>a.bad&&a.t<=s.now&&!(a.id in s.verdicts));
  const kids=[];
  if(!judged.length)kids.push(el('p',{},'You did not judge any alerts.'));
  else if(!wrong.length)kids.push(el('p',{},`You got ${judged.length===1?'it':`all ${judged.length}`} right.`));
  else kids.push(el('ul',{},...wrong.map(([a,real])=>el('li',{},`${clock(a.t)} ${RULES[a.rule].name}: you said ${real?'real':'false alarm'}, but it was ${a.bad?'part of the break-in':'harmless'}. ${RULES[a.rule].says(a)}${a.bad?'':` ${answer(a,d.w).text}`}`))));
  if(missed.length)kids.push(el('p',{},`${plural(missed.length,'real alert')} stayed unjudged: ${[...new Set(missed.map(a=>RULES[a.rule].name.toLowerCase()))].join(', ')}. Once the attacker is shut out, this matters less.`));
  $('d-calls').replaceChildren(...kids);
  const orders=d.w.story?[['Most likely real first','model'],['Most serious rule first','severity'],['Oldest first','arrival']].map(([name,order])=>{
    const x=standIn(s.seed,{model,order,options:options()});
    return el('tr',{},el('td',{},name),el('td',{},x.first===null?'Never':clock(x.first)),el('td',{},x.shutOut===null?'No':clock(x.shutOut)),el('td',{},x.reached<0?'Nowhere':LEVELS[x.reached]));
  }):[];
  $('d-orders').closest('.scroll').hidden=!orders.length;$('d-orders').closest('.scroll').previousElementSibling.hidden=!orders.length;$('d-orders').closest('.scroll').previousElementSibling.previousElementSibling.hidden=!orders.length;
  $('d-orders').replaceChildren(el('thead',{},el('tr',{},...['Order','Found a real alert','Shut them out','How far they got'].map(h=>el('th',{},h)))),el('tbody',{},...orders));
  report=[`# Shift debrief, Marlowbrook Supply (a simulation)`,'',`Shift ${s.seed}${s.busy?', busy':''}. ${title}. ${text}`,'','## Timeline','',...story.map(x=>`- ${clock(x.t)} ${x.who}: ${x.text}`),'','## Result','',...[...$('d-numbers').children].map(p=>`- ${p.firstChild.textContent} ${p.lastChild.textContent}`),''].join('\n');
  $('debrief').scrollIntoView();$('d-title').focus({preventScroll:true});
}

const fresh=()=>String(1000+Math.floor(Math.random()*9000));
document.querySelectorAll('[data-shift]').forEach(b=>b.addEventListener('click',()=>b.dataset.shift==='first'?start(FIRST,false,true):start(fresh(),b.dataset.shift==='busy')));
$('order').addEventListener('change',()=>render());
$('wait').addEventListener('click',()=>{
  const next=w.alerts.find(a=>a.t>s.now),to=next?next.t+.01:SHIFT;
  s.news=next?`New alert: ${RULES[next.rule].name.toLowerCase()}.`:'No more alerts today.';
  s.now=Math.min(SHIFT,to);render();
});
$('finish').addEventListener('click',finish);
for(const name of TABS){
  $(`tab-${name}`).addEventListener('click',()=>{tab(name);render()});
  $(`tab-${name}`).addEventListener('keydown',e=>{
    const step={ArrowRight:1,ArrowLeft:-1}[e.key];
    if(!step)return;
    e.preventDefault();
    const next=TABS[(TABS.indexOf(name)+step+TABS.length)%TABS.length];
    tab(next);render();$(`tab-${next}`).focus();
  });
}
$('back').addEventListener('click',()=>{$('wrap').hidden=true;$('clock').scrollIntoView({block:'center'});$('finish').focus({preventScroll:true})});
$('wrap').addEventListener('submit',e=>{e.preventDefault();end()});
$('search').addEventListener('submit',e=>{e.preventDefault();look($('query').value,false)});
$('tip-toggle').addEventListener('click',()=>{s.tips=!s.tips;render()});
$('again').addEventListener('click',()=>{$('debrief').hidden=true;$('start').hidden=false;history.replaceState(null,'',location.pathname);$('start').scrollIntoView()});
$('same').addEventListener('click',()=>start(s.seed,s.busy,s.tips));
$('save').addEventListener('click',()=>{const a=el('a',{href:URL.createObjectURL(new Blob([report],{type:'text/markdown'})),download:`shift-${s.seed}-debrief.md`});a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)});
let resize;addEventListener('resize',()=>{clearTimeout(resize);resize=setTimeout(()=>{if(s&&!$('desk').hidden&&!$('panel-map').hidden)drawMap(list.filter(a=>!(a.id in s.verdicts)),cased())},150)});

// A link to a shift opens that shift. A reload offers to carry on.
const linked=new URLSearchParams(location.hash.slice(1));
let kept=null;try{kept=JSON.parse(sessionStorage.getItem(KEEP))}catch{}
if(kept?.seed&&(!linked.get('shift')||linked.get('shift')===kept.seed)){
  $('resume').hidden=false;
  $('resume-button').addEventListener('click',()=>{s=kept;$('start').hidden=true;$('desk').hidden=false;replay();tab('case');render();$('desk').scrollIntoView()});
}else if(/^\w{1,12}$/.test(linked.get('shift')??''))start(linked.get('shift'),linked.has('busy'),linked.get('shift')===FIRST);
