// The operations centre: detection rules, alert ranking, the shift itself and the debrief.
// A shift is worked out again from its number and the analyst's actions, so nothing before an action can change.
import {World,ordinaryDay,random,SHIFT,HOME,person,machine} from './company.js';
import {STORIES,LEVELS,homeAt} from './attacks.js';
export {SHIFT,LEVELS};

export const COST={open:8,search:2,call:10,act:5}; // minutes of the analyst's shift
export const clock=t=>{const m=Math.floor(480+t+1e-6);return `${String(Math.floor(m/60)).padStart(2,'0')}:${String(m%60).padStart(2,'0')}`};

const SHELLS=['powershell.exe','mshta.exe','wscript.exe','cmd.exe'],OFFICE=['winword.exe','excel.exe'];
const LOOKING=/^(whoami|net |nltest|systeminfo|ipconfig)/;
const once=test=>e=>test(e)?[e]:null;
// Fires when enough matching events with the same key fall within a number of minutes.
const many=(test,key,enough,within,measure=list=>list.length)=>(e,seen)=>{
  if(!test(e))return null;
  const list=seen[key(e)]??=[];
  list.push(e);
  while(list[0].t<e.t-within)list.shift();
  return measure(list)>=enough?[...list]:null;
};
const distinct=field=>list=>new Set(list.map(e=>e[field])).size;
const total=field=>list=>list.reduce((sum,e)=>sum+e[field],0);
const steady=list=>{ // calls on a timer: at least six gaps that hardly differ
  if(list.length<7)return 0;
  const gaps=list.slice(-7).map(e=>e.t).map((t,i,a)=>t-a[i-1]).slice(1),mean=gaps.reduce((a,b)=>a+b)/6;
  return mean>2&&Math.max(...gaps.map(g=>Math.abs(g-mean)))<mean*.15?1:0;
};

// Each rule sees only the logs. "about" is what the alert is about, for grouping and for counting past alerts.
export const RULES={
  newSender:{name:'Attachment from a new sender',severity:1,about:'address',technique:['T1566.001','Spearphishing Attachment'],find:(e,seen,w)=>e.type==='email'&&e.attachment&&!e.sender&&w.addresses[e.address].days===0?[e]:null,
    says:a=>`Someone here got a file by email from ${a.address}, which has never written to the company before.`,
    judge:'New suppliers write all the time. Worry if the name imitates a supplier you already have, or if someone who got it then has other alerts.'},
  officeScript:{name:'A document started a script',severity:3,about:'machine',technique:['T1204.002','User Execution: Malicious File'],find:once(e=>e.type==='program'&&OFFICE.includes(e.parent)&&SHELLS.includes(e.image)),
    says:a=>`On ${a.machine}, a document ran a script. Documents rarely need to.`,
    judge:'Some workbooks do this on purpose, usually on the same computers every month. Worry if it is new there or came by email.'},
  encoded:{name:'Hidden command',severity:2,about:'machine',technique:['T1027.010','Command Obfuscation'],find:once(e=>e.type==='program'&&/-EncodedCommand/.test(e.cmd)),
    says:a=>`${a.machine} ran a command written in a scrambled form.`,judge:'The software installer does this every time. Worry if anything else started it.'},
  beacon:{name:'Calling the same place on a timer',severity:2,about:'machine',technique:['T1071.001','Web Protocols'],find:many(e=>e.type==='network'&&e.address&&!e.blocked,e=>`${e.machine}|${e.address}`,1,160,steady),
    says:a=>`${a.machine} contacts ${a.address} at even intervals. Malware checks in like this, and so do updaters.`,judge:'Look at how long the company has known the address. An address first seen today is a bad sign.'},
  memory:{name:'Password memory was read',severity:3,about:'machine',technique:['T1003.001','LSASS Memory'],find:once(e=>e.type==='program'&&/lsass/.test(e.cmd)),
    says:a=>`On ${a.machine}, ${a.events[0].image} read the memory where Windows keeps logins.`,judge:'Antivirus and backup programs do this. Worry if the program is anything else. Then every account that logged in there today may be stolen, not only its owner’s.'},
  looking:{name:'Someone is looking around',severity:1,about:'machine',technique:['T1087.002','Domain Account'],find:many(e=>e.type==='program'&&LOOKING.test(e.cmd),e=>`${e.machine}|${e.person}`,3,12),
    says:a=>`On ${a.machine}, several commands asked who the administrators are and how the network is laid out.`,judge:'The IT team does this while fixing things. Worry if the person is not in IT.'},
  remoteRun:{name:'One machine is controlling another',severity:2,about:'person',technique:['T1021','Remote Services'],find:once(e=>e.type==='program'&&e.image==='remote-shell.exe'),
    says:a=>`${a.person} ran commands on ${a.machine} from ${a.events[0].from}.`,judge:'Normal for IT, from their own computers. Worry if it came from someone else’s.'},
  autostart:{name:'Set to start by itself',severity:1,about:'machine',technique:['T1053','Scheduled Task/Job'],find:once(e=>e.type==='program'&&(e.image==='schtasks.exe'||e.image==='crontab')),
    says:a=>`On ${a.machine}, a program was set to run on a schedule.`,judge:'Most installers do it. Malware does it to survive a restart. Look at what started it.'},
  upload:{name:'Large upload',severity:2,about:'machine',technique:['T1567','Exfiltration Over Web Service'],find:many(e=>e.type==='network'&&e.address&&!e.blocked&&e.mb>=100,e=>`${e.machine}|${e.address}`,600,60,total('mb')),
    says:a=>`${a.machine} sent ${(a.events.reduce((s,e)=>s+e.mb,0)/1000).toFixed(1)} GB to ${a.address} within an hour.`,judge:'Marketing sends videos and the backup runs. Worry about new addresses, and about servers that never upload.'},
  massFiles:{name:'Hundreds of files at once',severity:2,about:'machine',technique:['T1039','Data from Network Shared Drive'],find:many(e=>e.type==='file'&&e.op!=='copied to USB',e=>`${e.machine}|${e.person}`,200,10,total('count')),
    says:a=>`${a.person} ${a.events.at(-1).op} ${a.events.reduce((s,e)=>s+e.count,0).toLocaleString('en-AU')} files within ten minutes.`,judge:'People do tidy folders. Look at whose files they are, and what else that person did today.'},
  wrongPassword:{name:'Many wrong passwords for one person',severity:1,about:'person',technique:['T1110.001','Password Guessing'],find:many(e=>e.type==='login'&&e.result==='wrong password'&&!e.blocked,e=>e.person,8,12),
    says:a=>`${a.person} had ${a.events.length} wrong passwords in a few minutes.`,judge:'Usually a forgotten password. Look at where the tries came from.'},
  spray:{name:'One address trying many accounts',severity:2,about:'address',technique:['T1110.003','Password Spraying'],find:many(e=>e.type==='login'&&e.result==='wrong password'&&!e.blocked&&!e.address.startsWith('10.'),e=>e.address,8,25,distinct('person')),
    says:a=>`${a.address} tried passwords for ${new Set(a.events.map(e=>e.person)).size} different people.`,judge:'This happens to every company. What matters is whether one of the tries worked. Search the address to find out.'},
  newCountry:{name:'Login from another country',severity:2,about:'person',technique:['T1078.004','Cloud Accounts'],find:once(e=>e.type==='login'&&e.result==='ok'&&e.country!==HOME&&!e.blocked),
    says:a=>`${a.person} logged in from ${a.events[0].country}.`,judge:'People travel. Check the calendar note, and whether they were at their desk today.'},
  phoneChecks:{name:'Refused phone checks',severity:2,about:'person',technique:['T1621','Multi-Factor Authentication Request Generation'],find:many(e=>e.type==='login'&&e.result==='phone check refused'&&!e.blocked,e=>e.person,5,20),
    says:a=>`${a.person} refused ${a.events.length} login checks on their phone.`,judge:'Attackers with a password send these until someone gives in. Look at where the login came from.'},
  inboxRule:{name:'New email rule',severity:1,about:'person',technique:['T1564.008','Email Hiding Rules'],find:once(e=>e.type==='cloud'&&e.op==='inbox rule added'&&!e.blocked),
    says:a=>`${a.person} added an email rule: ${a.events[0].detail}.`,judge:'Everyone tidies their inbox. Worry about rules that delete warnings or send mail outside.'},
  webProbe:{name:'Someone is testing the shop',severity:2,about:'address',technique:['T1190','Exploit Public-Facing Application'],find:many(e=>e.type==='web'&&e.status===404&&!e.blocked,e=>e.address,5,15),
    says:a=>`${a.address} asked the online shop for pages that only an attacker would try.`,judge:'It never stops, and it nearly always fails. Search the address for anything that got an answer of 200.'},
  webShell:{name:'The shop ran a system command',severity:3,about:'machine',technique:['T1505.003','Web Shell'],find:once(e=>e.type==='program'&&e.parent==='shop-server'),
    says:a=>`The online shop's program started another program on ${a.machine}.`,judge:'The shop does this to resize photos. Read the command itself.'},
  newAdmin:{name:'New administrator',severity:3,about:'person',technique:['T1098.007','Additional Local or Domain Groups'],find:once(e=>e.type==='account'),
    says:a=>`${a.person} gave administrator rights to ${a.events[0].target}.`,judge:'There should be a ticket, and the new administrator should work in IT.'},
  usb:{name:'Files copied to a USB stick',severity:1,about:'machine',technique:['T1052.001','Exfiltration over USB'],find:once(e=>e.type==='file'&&e.op==='copied to USB'),
    says:a=>`${a.person} copied ${a.events[0].count} files to a USB stick.`,judge:'Common before trade shows. Worry about customer files, or someone who is leaving.'},
  sweep:{name:'One machine is contacting many others',severity:2,about:'machine',technique:['T1046','Network Service Discovery'],find:many(e=>e.type==='network'&&e.to,e=>e.machine,15,15,distinct('to')),
    says:a=>`${a.machine} contacted ${new Set(a.events.map(e=>e.to)).size} machines in a few minutes.`,judge:'SCAN-1 does this every week. Worry if it is any other machine, above all a server.'},
  bankChange:{name:'Supplier bank details changed',severity:1,about:'person',technique:['T1657','Financial Theft'],find:once(e=>e.type==='cloud'&&e.op==='supplier bank details changed'&&!e.blocked),
    says:a=>`${a.person} changed the bank details for ${a.events[0].detail}.`,judge:'Suppliers do change banks. Check where the person was logged in from, and call them.'},
};
const QUIET=150; // minutes before the same rule can fire again for the same thing

function detect(w){
  const alerts=[],last={},seen={};
  for(const e of w.events)for(const [rule,{find,about}] of Object.entries(RULES)){
    const hits=find(e,seen[rule]??={},w);
    if(!hits)continue;
    const key=`${rule}|${rule==='beacon'||rule==='upload'?`${e.machine}|${e.address}`:e[about]}`;
    const open=last[key];
    if(open&&e.t-open.t<(rule==='beacon'?SHIFT:QUIET))continue;
    const outside=e.address&&!e.address.startsWith('10.')?e.address:null;
    last[key]={id:`${key}|${e.t.toFixed(3)}`,rule,t:e.t,machine:e.machine??null,person:e.person??null,address:outside,events:hits,bad:hits.some(h=>h.bad)};
    if(rule==='memory')last[key].logins=[...new Set(w.events.filter(x=>x.t<=e.t&&x.machine===e.machine&&x.person&&(x.type==='login'?x.result==='ok':x.image==='remote-shell.exe')).map(x=>x.person))];
    alerts.push(last[key]);
  }
  return alerts;
}

// Work out a whole shift. Actions are {t, kind: 'machine'|'person'|'address', id, undo?}.
export const NO_BREAK_IN=1/6;
export function storyFor(seed){const r=random(seed,'story');return r.chance(NO_BREAK_IN)?null:r.pick(Object.keys(STORIES))}
export function runShift(seed,actions=[],{story=storyFor(seed),noise=1}={}){
  const w=new World(seed,[...actions].sort((a,b)=>a.t-b.t));
  const about=story?STORIES[story](w):null; // first, so it gets its addresses before the ordinary day does
  ordinaryDay(w,noise);
  w.events.sort((a,b)=>a.t-b.t);w.stages.sort((a,b)=>a.t-b.t);
  w.alerts=detect(w);w.story=story;w.about=about;
  return w;
}

// What the alert ranking may know about an alert at a moment: rules, history, context and other alerts so far.
const HOUR4=240;
// False alarms per ordinary shift for each rule, counted over 300 shifts with no break-in.
export const RATE={newSender:2,officeScript:1.8,encoded:3.1,beacon:2,memory:1.2,looking:1.5,remoteRun:2.2,autostart:3.3,upload:2,massFiles:2.3,wrongPassword:2.5,spray:1.2,newCountry:1.9,phoneChecks:1,inboxRule:1.7,webProbe:4.2,webShell:0.7,newAdmin:0.6,usb:1.5,sweep:1.4,bankChange:1.4};
export const FEATURES=['severity','how often the rule is wrong','seen before here','new address','ticket','IT person','server','other rules, same machine','other rules, same person','other rules, same address','worst nearby','leaving the company','from abroad','two places at once','out of place'];
export function features(a,visible,w){
  const near={machine:new Set,person:new Set,address:new Set};
  let worst=0;
  for(const b of visible){
    if(b===a||b.rule===a.rule||Math.abs(b.t-a.t)>HOUR4)continue;
    for(const kind of Object.keys(near))if(a[kind]&&a[kind]===b[kind]&&!(kind==='person'&&person[a.person]?.service)&&!(kind==='machine'&&b.rule==='webProbe')){near[kind].add(b.rule);worst=Math.max(worst,RULES[b.rule].severity)}
  }
  const past=w.history[`${a.rule}|${a[RULES[a.rule].about]}`]??0,ticket=ticketFor(a,w);
  const e=a.events[0],who=person[a.person],host=machine[a.machine],abroad=e.country&&e.country!==HOME;
  // An account on a machine that isn't its own, or admin rights for someone outside IT.
  const odd=e.from?e.from!==who?.machine:e.target?!person[e.target].admin:!!(host?.owner&&who&&!who.service&&!who.admin&&host.owner!==who.id);
  const home=abroad&&e.result!=='wrong password'&&w.events.some(x=>x.t<=a.t&&x.type==='login'&&x.result==='ok'&&x.person===a.person&&x.country===HOME);
  return [RULES[a.rule].severity,RATE[a.rule],Math.log1p(past),a.address&&w.addresses[a.address]?.days===0?1:0,ticket?1:0,who?.admin?1:0,host?.team==='Servers'?1:0,
    Math.min(near.machine.size,4),Math.min(near.person.size,4),Math.min(near.address.size,3),worst,w.notes[a.person]?.startsWith('Has resigned')?1:0,abroad?1:0,home?1:0,odd?1:0];
}
export function ticketFor(a,w){
  return w.tickets.find(k=>k.t<=a.t&&a.t-k.t<HOUR4&&((k.person&&k.person===a.person&&(!k.machine||k.machine===a.machine))||(!k.person&&k.machine===a.machine)))??null;
}
export function score(x,model){return 1/(1+Math.exp(-(model.intercept+x.reduce((s,v,i)=>s+v*model.weights[i],0))))}

// The alerts on screen, most likely to be real first.
export const ORDERS={
  model:(a,b)=>b.score-a.score||a.t-b.t,
  severity:(a,b)=>RULES[b.rule].severity-RULES[a.rule].severity||a.t-b.t,
  arrival:(a,b)=>a.t-b.t,
};
export function queue(w,now,model,order='model'){
  const visible=w.alerts.filter(a=>a.t<=now);
  for(const a of visible){a.x=features(a,visible,w);a.score=model?score(a.x,model):0}
  return visible.sort(ORDERS[order]);
}

const WORDS={'seen before here':'It has happened here before','new address':'The address was first seen today','ticket':'An IT ticket explains it','IT person':'The person works in IT','server':'It is on a server',
  'other rules, same machine':'Other alerts on the same machine','other rules, same person':'Other alerts about the same person','other rules, same address':'Other alerts about the same address','worst nearby':'A related alert is serious','leaving the company':'The person is leaving the company','how often the rule is wrong':'This rule is often wrong','from abroad':'It came from another country','two places at once':'The person also logged in here today','out of place':'The account is not where it belongs'};
// The facts that moved an alert most, compared with an average one.
export function reasons(a,model){
  return FEATURES.map((name,i)=>({name,push:(a.x[i]-model.average[i])*model.weights[i],on:a.x[i]>0}))
    .filter(f=>f.on&&WORDS[f.name]&&Math.abs(f.push)>.15).sort((p,q)=>Math.abs(q.push)-Math.abs(p.push)).slice(0,4)
    .map(f=>({text:WORDS[f.name],up:f.push>0}));
}

export function answer(a,w){
  const e=a.events.find(e=>e.bad)??a.events[0];
  if(e.why)return {who:a.person,text:e.why};
  const p=person[a.person];
  if(!p||p.service||machine[a.machine]?.team==='Servers')return {who:'IT',text:'Nobody in IT has work planned there, and nobody recognises it.'};
  const opened=e.type!=='email'&&w.events.some(x=>x.bad&&x.t<=a.t&&x.person===a.person&&x.image==='winword.exe');
  if(e.type==='email')return {who:p.id,text:'I did not expect that email, and I do not know the sender.'};
  return {who:p.id,text:opened?'No, that was not me. I opened an invoice earlier and nothing seemed to happen.':p.admin?'No, that was not me. I have not touched that machine today.':'No, I do not know anything about that.'};
}

// Ways in that the attacker still has at time t.
export function accessLeft(w,t){
  const left=[];
  for(const i of w.implants)if(i.since<=t&&(homeAt(w,i,t)||(w.off('machine',i.host,t)===null&&i.homes.some(h=>w.off('address',h,t)===null))))left.push(i.host);
  for(const s of w.stolen)if(s.since<=t&&w.off('person',s.who,t)===null)left.push(s.who);
  if(w.story==='shop'&&w.stages.some(s=>s.level===0&&s.t<=t)&&w.off('machine','SHOP-1',t)===null)left.push('SHOP-1');
  return [...new Set(left)];
}

// Hours of work lost to things switched off, split by whether the attacker had touched them.
export function lostWork(w,until){
  const out={needed:0,needless:0},spans={};
  for(const kind of ['machine','person'])for(const id of new Set(w.actions.filter(a=>a.kind===kind).map(a=>a.id))){
    const list=w.actions.filter(a=>a.kind===kind&&a.id===id);
    let from=null,minutes=0;
    for(const a of list)if(a.undo){if(from!==null)minutes+=Math.min(a.t,until)-Math.min(from,until);from=null}else from??=a.t;
    if(from!==null)minutes+=Math.max(0,until-from);
    const who=kind==='person'?person[id]:machine[id],owner=kind==='person'?(who.service?who.machine:id):who.owner??id; // one person offline twice counts once
    const hours=minutes/60*(who.staff??1),before=spans[owner];
    if(!before||hours>before.hours)spans[owner]={hours,needed:w.touched.has(id)||before?.needed};
    else before.needed||=w.touched.has(id);
  }
  for(const s of Object.values(spans))out[s.needed?'needed':'needless']+=s.hours;
  return out;
}

// How far the attacker got, when they were shut out, and what would have happened with nobody watching.
export function debrief(seed,actions,options){
  const w=runShift(seed,actions,options),alone=runShift(seed,[],options),end=SHIFT-1e-6;
  const reached=x=>x.stages.reduce((m,s)=>Math.max(m,s.level),-1);
  const left=w.story?accessLeft(w,end):[];
  let shutOut=null;
  if(w.story&&!left.length&&w.stages.length)shutOut=w.actions.filter(a=>!a.undo).map(a=>a.t).find(t=>t>=w.stages[0].t&&!accessLeft(w,Math.max(t,w.stages.at(-1).t)).length&&!w.stages.some(s=>s.t>t))??null;
  return {w,alone,reached:reached(w),unwatched:reached(alone),left,shutOut,lost:lostWork(w,SHIFT)};
}

// A stand-in analyst that judges every alert correctly and only differs in which it opens first.
export function standIn(seed,{model,order='model',options={},pace=1}={}){
  const actions=[],done=new Set;
  let now=0,opened=0,first=null,firstOpened=null,w=runShift(seed,[],options);
  while(now<SHIFT){
    const next=queue(w,now,model,order).find(a=>!done.has(a.id));
    if(!next){
      const soon=w.alerts.find(a=>a.t>now);
      if(!soon)break;
      now=soon.t;continue;
    }
    done.add(next.id);opened++;now+=COST.open*pace;
    if(!next.bad)continue;
    if(first===null){first=now;firstOpened=opened}
    // Switch off what the alert names, then anything else that has contacted the same address.
    const targets=[];
    if(next.address)targets.push(['address',next.address]);
    if(next.rule==='newSender')targets.length=1;
    else{
      if(next.machine)targets.push(['machine',next.machine]);
      if(next.person&&(!next.machine||['newAdmin','remoteRun','bankChange','massFiles','usb'].includes(next.rule)))targets.push(['person',next.person]);
      if(next.rule==='newAdmin'){targets.push(['person',next.events[0].target]);targets.splice(targets.findIndex(t=>t[1]==='DC-1'),1)}
      for(const id of next.logins??[])targets.push(['person',id]);
      if(next.rule==='remoteRun')targets.push(['machine',next.events[0].from]);
      if(next.address&&next.rule==='beacon'){now+=COST.search*pace;for(const e of w.events)if(e.t<=now&&e.type==='network'&&e.address===next.address)targets.push(['machine',e.machine])}
    }
    for(const [kind,id] of targets)if(!actions.some(a=>a.kind===kind&&a.id===id)){now+=COST.act*pace;actions.push({t:now,kind,id})}
    w=runShift(seed,actions,options);
  }
  return {actions,opened,first,firstOpened,...debrief(seed,actions,options)};
}

// What an alert names that could be switched off.
export function named(a){
  const e=a.events[0],out=[];
  if(a.address)out.push(['address',a.address]);
  if(!['spray','webProbe','newSender'].includes(a.rule)){
    if(a.machine)out.push(['machine',a.machine]);
    if(e.from)out.push(['machine',e.from]);
    if(a.person)out.push(['person',a.person]);
    if(e.target)out.push(['person',e.target]);
    for(const id of a.logins??[])if(id!==a.person)out.push(['person',id]);
  }
  return out;
}

// One log entry as a line of text.
export function describe(e){
  const as=e.person?` by ${e.person}`:'';
  const line={
    login:()=>`${e.person} login from ${e.country} (${e.address})${e.machine?` on ${e.machine}`:''}: ${e.result}`,
    program:()=>`${e.machine}: ${e.parent} started ${e.image}${as}: ${e.cmd}`,
    network:()=>e.to?`${e.machine} contacted ${e.to}${as}`:`${e.machine} sent ${e.mb} MB to ${e.address}${as}`,
    file:()=>`${e.machine}: ${e.count.toLocaleString('en-AU')} file${e.count===1?'':'s'} ${e.op}${as}: ${e.path}`,
    email:()=>`to ${e.person} from ${e.sender?`${e.sender}, linking to ${e.address}`:e.address}: “${e.subject}”${e.attachment&&e.attachment!=='link'?` with ${e.attachment}`:''}`,
    web:()=>`${e.address} asked ${e.machine} for ${e.path}: ${e.status}`,
    cloud:()=>`${e.person} from ${e.address}: ${e.op}: ${e.detail}`,
    account:()=>`${e.person} on ${e.machine}: ${e.target} ${e.op}`,
  }[e.type]();
  return e.blocked?`${line} [blocked]`:line;
}

// Search the log up to now. Words must all match. "machine:", "person:", "address:" and "type:" match one field exactly.
export function search(w,query,now){
  const words=query.toLowerCase().split(/\s+/).filter(Boolean);
  if(!words.length)return [];
  const tests=words.map(word=>{
    const [,field,value]=word.match(/^(machine|person|address|type):(.+)$/)??[];
    if(field)return e=>[e[field],...(field==='machine'?[e.to,e.from]:field==='person'?[e.target,e.sender]:[])].some(x=>x?.toLowerCase()===value);
    return e=>describe(e).toLowerCase().includes(word);
  });
  return w.events.filter(e=>e.t<=now&&tests.every(test=>test(e))).reverse();
}
