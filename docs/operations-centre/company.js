// Marlowbrook Supply, a company that doesn't exist, and an ordinary day there.
// Web names end in .example and outside addresses come from ranges kept for documentation, so none of them can be real.

export const SHIFT=480; // minutes, from 08:00 to 16:00
export const HOME='Australia';

// The same seed and name always give the same numbers, so a shift can be replayed exactly.
export function random(seed,name=''){
  let a=2166136261;
  for(const c of `${seed}/${name}`){a^=c.charCodeAt(0);a=Math.imul(a,16777619)}
  const next=()=>{a=a+0x6D2B79F5|0;let t=Math.imul(a^a>>>15,1|a);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296};
  for(let i=0;i<4;i++)next();
  const r={next,between:(lo,hi)=>lo+next()*(hi-lo),whole:(lo,hi)=>Math.floor(lo+next()*(hi-lo+1)),pick:list=>list[Math.floor(next()*list.length)],chance:p=>next()<p};
  r.some=(list,n)=>{const left=[...list],out=[];while(out.length<n&&left.length)out.push(left.splice(Math.floor(next()*left.length),1)[0]);return out};
  r.count=mean=>{let n=0,p=next();const stop=Math.exp(-mean);while(p>stop){n++;p*=next()}return n};
  return r;
}

const FIRST='Aaliyah Aaron Amira Angus Asha Ben Bianca Caleb Carmen Chloe Dane Deepa Elena Eli Farah Felix Grace Hamish Hana Hugo Imogen Isaac Jada Jonah Kai Keira Kiran Lachlan Leila Liam Mae Marcus Mei Mila Nadia Nikhil Noah Olive Omar Pia Priya Quinn Rafael Rosa Ruby Samir Sione Tessa Theo Zara'.split(' ');
const LAST='Abbott Ahmed Barnes Bell Castillo Chen Clarke Costa Dalton Dixon Ellis Farrell Ferrari Fraser Gupta Hall Hughes Ibrahim Jansen Kelly Khan Kumar Lang Lopez Mason Meyer Moore Nair Nguyen Novak Okafor Osborne Park Patel Quigley Reid Rossi Sato Shaw Singh Soto Tan Taylor Turner Vargas Walsh Weber Wong Young Zhang'.split(' ');
export const TEAMS={Sales:['SAL',22],Finance:['FIN',10],Warehouse:['WAR',16],Marketing:['MKT',8],Support:['SUP',14],Design:['DES',6],People:['PPL',4],Management:['MGT',4],IT:['IT',6]};

export const people=[],machines=[];
{
  const r=random('marlowbrook'),first=r.some(FIRST,50),last=r.some(LAST,50);
  let i=0;
  for(const [team,[code,size]] of Object.entries(TEAMS))for(let n=1;n<=size;n++,i++){
    const f=first[i%50],l=last[(i*7+Math.floor(i/50))%50],machine=`${code}-${String(n).padStart(2,'0')}`;
    people.push({id:`${f}.${l}`.toLowerCase(),name:`${f} ${l}`,team,machine,admin:team==='IT'});
    machines.push({id:machine,team,owner:people.at(-1).id,job:`${f} ${l}'s computer`,staff:1,weight:1});
  }
}
// How many people stop working if a server goes offline, roughly.
for(const [id,job,staff] of [
  ['FILES-1','Shared files for every team',45],['DB-1','Customer and order database',30],['SHOP-1','The online shop, open to the internet',25],
  ['DC-1','Checks every login',90],['BACKUP-1','Nightly backups',2],['DEPLOY-1','Installs software on every computer',2],['SCAN-1','Checks machines for weaknesses',1],['PRINT-1','Printers',10]])
  machines.push({id,team:'Servers',owner:null,job,staff,weight:id==='PRINT-1'||id==='SCAN-1'?2:3});
export const services=[
  {id:'svc.shop',name:'The online shop',team:'Service account',machine:'SHOP-1',service:true,staff:25},
  {id:'svc.deploy',name:'Software installer',team:'Service account',machine:'DEPLOY-1',service:true,staff:2},
  {id:'svc.backup',name:'Backup job',team:'Service account',machine:'BACKUP-1',service:true,staff:2}];
export const person=Object.fromEntries([...people,...services].map(p=>[p.id,p]));
export const machine=Object.fromEntries(machines.map(m=>[m.id,m]));
const team=name=>people.filter(p=>p.team===name);

const EVERYDAY=['mail.office-suite.example','docs.office-suite.example','search.example','news.example','maps.example','video-calls.example','bank-portal.example','couriers.example'];
// Odd names for both harmless and hostile addresses, so a strange name alone proves nothing.
const ODD='telemetry-hub metrics-relay cdn-assets-7 syncpoint edge-cache-au api-gatehouse statusbeat widget-feed licence-check cloud-render fontdepot weatherbar notify-line appkit-stats pixel-store updatebay tracklane quickpoll signal-post datacove'.split(' ').map(n=>`${n}.example`);
const SUPPLIERS='brightpan-kitchens ovenworks harrow-steel glasshouse-imports ladle-and-co tidewater-pots northside-packaging copperline'.split(' ').map(n=>`${n}.example`);
const AWAY=['Singapore','New Zealand','Japan','United States','Germany','Vietnam'];
export const RISKY=['Romania','Brazil','Netherlands','United States','Vietnam','Germany'];
const ip=(r,net)=>`${net}.${r.whole(2,250)}`;

// The day so far: what happens, and what the analyst has switched off.
export class World{
  constructor(seed,actions=[]){
    this.seed=seed;this.events=[];this.stages=[];this.touched=new Set();this.addresses={};this.tickets=[];this.notes={};this.history={};this.implants=[];this.stolen=[];
    this.actions=actions;
    this.r=random(seed,'day');
    this.odd=this.r.some(ODD,ODD.length);
    this.suppliers=this.r.some(SUPPLIERS,SUPPLIERS.length);
    for(const a of EVERYDAY)this.addresses[a]={days:900,used:'by most of the company'};
    for(const a of SUPPLIERS)this.addresses[a]={days:400,used:'a supplier'};
    this.leavers=this.r.some(people.filter(p=>['Sales','Design','Marketing','Support'].includes(p.team)),2);
    // Who is travelling is settled first, so nobody can be at their desk and overseas at once.
    this.away=this.r.some(people.filter(p=>['Sales','Management','Marketing'].includes(p.team)&&!this.leavers.includes(p)),this.r.count(1.8));
    for(const p of this.leavers)this.notes[p.id]=`Has resigned. Last day is ${this.r.pick(['Friday','Wednesday next week','the end of the month'])}.`;
  }
  here(list){return list.filter(p=>!this.away.includes(p))}
  // Was something switched off at time t? Only actions taken by then count.
  off(kind,id,t){
    let since=null;
    for(const a of this.actions)if(a.t<=t&&a.kind===kind&&a.id===id)since=a.undo?null:since??a.t;
    return since;
  }
  address(name,days,used=''){this.addresses[name]??={days,used};return name}
  emit(t,type,fields){
    if(t>=SHIFT||fields.machine&&!fields.bad&&this.away.some(p=>p.machine===fields.machine))return;
    const e={t,type,...fields};
    if(e.machine&&this.off('machine',e.machine,t)!==null)return;
    if(e.person&&this.off('person',e.person,t)!==null){
      if(type!=='login')return;
      e.result='locked';
    }
    if(e.address&&this.off('address',e.address,t)!==null)e.blocked=true;
    this.events.push(e);
  }
  ticket(t,who,where,text){this.tickets.push({t,person:who,machine:where,text})}
  seenBefore(rule,key,times){this.history[`${rule}|${key}`]=times}
}

// Quiet everyday activity: logins, programs, websites, email and files.
function routine(w){
  const r=random(w.seed,'routine');
  for(const p of people){
    if(w.away.includes(p)||r.chance(.06))continue; // travelling or off today
    const here={machine:p.machine,person:p.id},start=r.between(-5,55);
    w.emit(Math.max(start,.1),'login',{...here,result:'ok',country:HOME,address:'10.0.0.1'});
    for(const image of r.some(['outlook.exe','browser.exe','excel.exe','winword.exe','teams.exe'],r.whole(2,4)))w.emit(Math.max(start,1)+r.between(1,25),'program',{...here,parent:'explorer.exe',image,cmd:image});
    for(let n=r.whole(8,16);n;n--)w.emit(r.between(Math.max(start,2),SHIFT),'network',{...here,address:r.pick(EVERYDAY),mb:+r.between(.1,9).toFixed(1)});
    for(let n=r.whole(2,6);n;n--)w.emit(r.between(Math.max(start,2),SHIFT),'file',{...here,op:r.pick(['opened','saved']),count:r.whole(1,6),path:`FILES-1/${p.team.toLowerCase()}`});
    for(let n=r.whole(1,3);n;n--)w.emit(r.between(Math.max(start,2),SHIFT),'email',{person:p.id,address:r.pick(SUPPLIERS),subject:r.pick(['Order update','Delivery times this week','Re: stock list','Quote attached','Catalogue changes']),attachment:r.chance(.3)?'order.pdf':''});
  }
  for(let t=5;t<SHIFT;t+=r.between(4,9))w.emit(t,'web',{machine:'SHOP-1',address:ip(r,'198.51.100'),path:r.pick(['/','/pans','/basket','/checkout','/search?q=wok']),status:200});
}

// Harmless things that look like attacks. Each comes with the answer someone would give if asked.
const MESSY={
  newSupplier:[2.6,(w,r,t)=>{
    const from=w.address(`${r.pick(['swift','amber','coastal','metro','prime','union'])}-${r.pick(['trays','linen','cutlery','freight','glass','labels'])}.example`,r.chance(.75)?0:r.whole(3,200)),why='Yes, that is a new supplier. We met them at the trade show.';
    for(const p of r.some([...team('Finance'),...team('Sales'),...team('Support')],r.whole(1,5)))w.emit(t+r.between(0,3),'email',{person:p.id,address:from,subject:r.pick(['Invoice for your order','Price list','Updated account details','Your quote']),attachment:r.pick(['quote.pdf','invoice.docm','prices.xlsm','details.html']),why});
  }],
  macroBook:[1.5,(w,r,t)=>{
    const p=team('Finance')[r.whole(0,2)];
    w.seenBefore('officeScript',p.machine,r.whole(9,25));
    w.emit(t,'program',{machine:p.machine,person:p.id,parent:'excel.exe',image:'powershell.exe',cmd:'powershell -File month-end.ps1',why:'That is our month-end workbook. It runs a script to fetch exchange rates.'});
  }],
  oddMacro:[.5,(w,r,t)=>{
    const p=r.pick([...team('Sales'),...team('Warehouse')]);
    w.emit(t,'program',{machine:p.machine,person:p.id,parent:'excel.exe',image:r.pick(['powershell.exe','wscript.exe']),cmd:'powershell -File labels.ps1',why:'I found a spreadsheet that prints labels for me. It runs a little script.'});
  }],
  deploy:[1.7,(w,r,t)=>{
    const why='That is our software installer. It always sends its commands encoded.';
    if(r.chance(.75))w.ticket(t-30,'svc.deploy',null,r.pick(['Update the web browser on all computers','Install the new label printer driver','Roll out the monthly updates']));
    for(const p of r.some(people,r.whole(1,3))){
      w.seenBefore('encoded',p.machine,r.whole(2,8));
      w.emit(t+=r.between(1,4),'program',{machine:p.machine,person:'svc.deploy',parent:'deploy-agent.exe',image:'powershell.exe',cmd:'powershell -EncodedCommand SQBuAHMAdABhAGwAbAA=',why});
      if(r.chance(.35))w.emit(t+1,'program',{machine:p.machine,person:'svc.deploy',parent:'deploy-agent.exe',image:'schtasks.exe',cmd:'schtasks /create /tn "Updater"',why});
    }
  }],
  updater:[2.2,(w,r,t)=>{
    const days=r.chance(.7)?r.whole(20,700):0,to=w.address(w.odd.pop(),days),every=r.between(4,16),why='IT looked at it: a small app that checks for updates on a timer.';
    const p=r.pick(people);
    if(days)w.seenBefore('beacon',p.machine,r.whole(1,12));
    for(let n=t;n<Math.min(SHIFT,t+260);n+=every*r.between(.94,1.06))w.emit(n,'network',{machine:p.machine,person:p.id,address:to,mb:.1,why});
  }],
  scanner:[1.1,(w,r,t)=>{
    if(r.chance(.6))w.ticket(t-60,null,'SCAN-1','Weekly check of all machines for weaknesses');
    w.seenBefore('sweep','SCAN-1',r.whole(4,9));
    for(const m of r.some(machines,28))w.emit(t+=r.between(.1,.4),'network',{machine:'SCAN-1',to:m.id,mb:.1,why:'That is the weekly security scan.'});
  }],
  printers:[.6,(w,r,t)=>{
    const p=r.pick(team('IT'));
    for(const m of r.some(machines,20))w.emit(t+=r.between(.1,.5),'network',{machine:p.machine,person:p.id,to:m.id,mb:.1,why:'I was looking for a printer that had changed its network address.'});
  }],
  helpdesk:[2.4,(w,r,t)=>{
    const p=r.pick(team('IT')),host=r.pick(people).machine,why=`Yes, that was me, fixing ${host}.`;
    if(r.chance(.65))w.ticket(t-r.between(10,60),p.id,host,r.pick(['Computer is slow','Cannot open shared files','Email keeps asking for a password','Printer will not connect']));
    if(r.chance(.5))w.seenBefore('remoteRun',p.id,r.whole(3,20));
    w.emit(t,'program',{machine:host,person:p.id,parent:'services.exe',image:'remote-shell.exe',cmd:`remote-shell from ${p.machine}`,from:p.machine,why});
    if(r.chance(.6))['whoami','net group "Domain Admins"','ipconfig /all','net user'].forEach((cmd,i)=>w.emit(t+1+i*1.4,'program',{machine:host,person:p.id,parent:'remote-shell.exe',image:cmd.split(' ')[0]+'.exe',cmd,why}));
  }],
  antivirus:[1.2,(w,r,t)=>{
    const p=r.pick(people);
    if(r.chance(.8))w.seenBefore('memory',p.machine,r.whole(1,9));
    w.emit(t,'program',{machine:p.machine,person:p.id,parent:'services.exe',image:r.pick(['antivirus.exe','backup-agent.exe']),cmd:'read memory of lsass.exe',why:'IT says the antivirus does that during a full scan.'});
  }],
  install:[2.3,(w,r,t)=>{
    const p=r.pick(people);
    w.emit(t,'program',{machine:p.machine,person:p.id,parent:'setup.exe',image:'schtasks.exe',cmd:`schtasks /create /tn "${r.pick(['Colour profile','Meeting add-in','PDF helper','Keyboard tools'])}"`,why:'I installed a small program this morning. It starts itself now.'});
  }],
  video:[1.6,(w,r,t)=>{
    const p=r.pick([...team('Marketing'),...team('Design')]),known=r.chance(.65),to=w.address(known?'agency-share.example':w.odd.pop(),known?r.whole(60,500):0,known?'by the marketing team':'');
    if(known)w.seenBefore('upload',p.machine,r.whole(2,10));
    for(let n=r.whole(2,4);n;n--)w.emit(t+=r.between(2,9),'network',{machine:p.machine,person:p.id,address:to,mb:Math.round(r.between(300,1500)),why:'I sent the new product video to our agency.'});
  }],
  backup:[.7,(w,r,t)=>{
    w.address('vault-storage.example',800,'by the backup server');w.seenBefore('upload','BACKUP-1',r.whole(20,30));w.seenBefore('massFiles','BACKUP-1',r.whole(20,30));
    w.emit(t,'file',{machine:'BACKUP-1',person:'svc.backup',op:'opened',count:r.whole(900,4000),path:'FILES-1/all',why:'That is the backup. Last night’s ran late.'});
    for(let n=3;n;n--)w.emit(t+=r.between(3,9),'network',{machine:'BACKUP-1',person:'svc.backup',address:'vault-storage.example',mb:Math.round(r.between(900,4000)),why:'That is the backup. Last night’s ran late.'});
  }],
  tidy:[2,(w,r,t)=>{
    const p=r.pick([...team('Design'),...team('Sales'),...team('People'),...team('Marketing')]);
    if(r.chance(.4))w.seenBefore('massFiles',p.machine,r.whole(1,6));
    w.emit(t,'file',{machine:p.machine,person:p.id,op:r.pick(['opened','renamed','moved']),count:r.whole(220,900),path:`FILES-1/${p.team.toLowerCase()}`,why:'I was sorting out last year’s folders.'});
  }],
  forgot:[2.6,(w,r,t)=>{
    const p=r.pick(people),n=r.whole(8,14),why='I came back from leave and could not remember my password.';
    for(let i=0;i<n;i++)w.emit(t+=r.between(.2,.9),'login',{machine:p.machine,person:p.id,result:'wrong password',country:HOME,address:'10.0.0.1',why});
    if(r.chance(.8))w.emit(t+2,'login',{machine:p.machine,person:p.id,result:'ok',country:HOME,address:'10.0.0.1',why});
  }],
  sprayNoise:[1.3,(w,r,t)=>{
    const from=ip(r,'198.51.100');w.address(from,r.chance(.5)?r.whole(1,60):0);
    for(const p of r.some(people,r.whole(9,18)))w.emit(t+=r.between(.3,1.2),'login',{person:p.id,result:'wrong password',country:r.pick(RISKY),address:from,why:'Not me, but nobody got in either. We see guesses like that most days.'});
  }],
  phone:[1,(w,r,t)=>{
    const p=r.pick(people),n=r.whole(5,8),why='My phone kept asking and I pressed the wrong button.';
    for(let i=0;i<n;i++)w.emit(t+=r.between(.3,1.5),'login',{machine:p.machine,person:p.id,result:'phone check refused',country:HOME,address:'10.0.0.1',why});
    w.emit(t+1,'login',{machine:p.machine,person:p.id,result:'ok',country:HOME,address:'10.0.0.1',why});
  }],
  inbox:[1.7,(w,r,t)=>{
    const p=r.pick(people);
    w.emit(t,'cloud',{person:p.id,op:'inbox rule added',detail:r.pick(['Move “newsletter” to Archive','Forward “roster” to a teammate','Move “invoice” to the Invoices folder','Delete “out of office”']),address:'10.0.0.1',why:'Yes, I am trying to keep my inbox tidy.'});
  }],
  webProbe:[4.2,(w,r,t)=>{
    const from=ip(r,'198.51.100');w.address(from,r.chance(.3)?r.whole(1,90):0);
    for(let n=r.whole(6,14);n;n--)w.emit(t+=r.between(.05,.5),'web',{machine:'SHOP-1',address:from,path:r.pick(['/wp-login.php','/.env','/admin.php?id=1%27--','/../../etc/passwd','/search?q=%27OR%271%27=%271']),status:404,why:'Every website gets these all day. None of them worked.'});
  }],
  shopTool:[.8,(w,r,t)=>{
    w.seenBefore('webShell','SHOP-1',r.whole(2,9));
    w.emit(t,'program',{machine:'SHOP-1',person:'svc.shop',parent:'shop-server',image:'sh',cmd:'sh -c "convert photo.png -resize 800 photo.jpg"',why:'The shop resizes product photos that way.'});
  }],
  newAdmin:[.7,(w,r,t)=>{
    const [p,to]=r.some(team('IT'),2);
    if(r.chance(.7))w.ticket(t-r.between(20,90),p.id,null,`Give ${to.name} admin rights for the server move`);
    w.emit(t,'account',{machine:'DC-1',person:p.id,op:'added to the admin group',target:to.id,why:'Yes, that was approved for the server move.'});
  }],
  usb:[1.6,(w,r,t)=>{
    const p=r.pick([...team('Marketing'),...team('Warehouse'),...team('Sales'),...team('Design')]);
    if(r.chance(.3))w.seenBefore('usb',p.machine,r.whole(1,5));
    w.emit(t,'file',{machine:p.machine,person:p.id,op:'copied to USB',count:r.whole(25,160),path:`FILES-1/${p.team.toLowerCase()}`,why:'I put the slides and photos on a stick for the trade show.'});
  }],
  bank:[1.5,(w,r,t)=>{
    const p=r.pick(team('Finance'));
    w.emit(t,'cloud',{machine:p.machine,person:p.id,op:'supplier bank details changed',detail:r.pick(w.suppliers),address:'10.0.0.1',why:'The supplier changed banks. I rang them on their usual number to check.'});
  }],
};

function travel(w){
  const r=random(w.seed,'travel');
  for(const p of w.away){
    const place=r.pick(AWAY),from=ip(r,'198.51.100');
    w.address(from,0);
    if(r.chance(.65))w.notes[p.id]??=`Calendar says: in ${place} this week.`;
    w.emit(r.between(3,SHIFT-25),'login',{person:p.id,result:'ok',country:place,address:from,why:`Yes, I am in ${place} for work this week.`});
  }
}

export function ordinaryDay(w,noise=1){
  routine(w);travel(w);
  for(const [name,[mean,make]] of Object.entries(MESSY)){
    const r=random(w.seed,name);
    for(let n=r.count(mean*noise);n;n--)make(w,r,r.between(3,SHIFT-25));
  }
}
export {team,ip};
