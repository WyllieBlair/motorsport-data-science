// Five ways in. Each attacker works in steps, needs working access for every step, and tries another way when one is cut.
import {people,machine,team,ip,SHIFT,RISKY,HOME,random} from './company.js';

export const LEVELS=['Got in','Took hold','Stole logins','Spread','Took data','Did damage'];
const BACKUP_DELAY=25; // minutes until malware gives up on a blocked address and tries its second

class Attack{
  constructor(w,name){this.w=w;this.r=random(w.seed,`attack ${name}`)}
  // Something the attacker achieved, for the debrief.
  stage(t,level,text,...touched){if(t<SHIFT){this.w.stages.push({t,level,text,touched});touched.forEach(x=>this.w.touched.add(x))}}
  touch(...ids){ids.forEach(x=>this.w.touched.add(x))}
  emit(t,type,fields){this.w.emit(t,type,{...fields,bad:true})}
  newAddress(name){return this.w.address(name,this.r.chance(.85)?0:this.r.whole(5,60))}
  // Malware on a machine that calls home on a timer.
  implant(t,host,who,homes,every){
    const it={host,since:t,homes};
    this.w.implants.push(it);this.touch(host,...homes);
    for(let n=t;n<SHIFT;n+=every*this.r.between(.93,1.07)){
      const to=homeAt(this.w,it,n)??homes[0];
      this.emit(n,'network',{machine:host,person:who,address:to,mb:.1});
    }
    return it;
  }
  // Wait, then act as soon as there is a way to. Gives up at the end of the shift.
  step(t,wait,way,act){
    if(t===null)return null;
    for(t+=wait;t<SHIFT;t+=12){
      const how=way(t);
      if(how){act(t,how);return t}
    }
    return null;
  }
  // IT staff log in to other people's computers to fix them, and leave their login in that computer's memory.
  helped(admin,host){this.w.emit(this.r.between(2,20),'login',{machine:host,person:admin.id,result:'ok',country:HOME,address:'10.0.0.1'})}
  live(t){return this.w.implants.find(i=>i.since<=t&&homeAt(this.w,i,t))}
  free(who,t){return this.w.off('person',who,t)===null}
  up(host,t){return this.w.off('machine',host,t)===null}
  open(address,t){return this.w.off('address',address,t)===null}
  steal(t,who){this.w.stolen.push({who,since:t});this.touch(who)}
}
// Which address the malware can reach at time t, if any.
export function homeAt(w,it,t){
  if(w.off('machine',it.host,t)!==null)return null;
  const cut=w.off('address',it.homes[0],t);
  if(cut===null)return it.homes[0];
  return it.homes[1]&&t>=Math.max(cut,it.since)+BACKUP_DELAY&&w.off('address',it.homes[1],t)===null?it.homes[1]:null;
}

const RECON=['whoami /all','net group "Domain Admins"','nltest /dclist:','net view','systeminfo'];

function invoice(w){
  const a=new Attack(w,'invoice'),{r}=a;
  let t=r.between(25,110);
  const sender=a.newAddress(`${w.suppliers[0].replace('.example','')}-billing.example`),homes=[a.newAddress(w.odd.pop()),a.newAddress(w.odd.pop())],store=[a.newAddress(w.odd.pop()),a.newAddress(w.odd.pop())];
  const targets=r.some(w.here([...team('Finance'),...team('Sales'),...team('Support')]),r.whole(4,7)),victim=targets[0],neighbour=r.pick(w.here(people).filter(p=>p.team===victim.team&&p!==victim)),admins=r.some(team('IT'),2);
  a.touch(sender);
  a.helped(admins[0],victim.machine);a.helped(admins[1],neighbour.machine);
  for(const p of targets)a.emit(t+r.between(0,2),'email',{person:p.id,address:sender,subject:'Overdue invoice, please check today',attachment:'invoice-4471.docm'});
  a.stage(t,0,`An email pretending to be from the supplier ${w.suppliers[0]} reached ${targets.length} people.`,sender);
  t=a.step(t,r.between(5,25),n=>a.open(sender,n)&&a.up(victim.machine,n),n=>{
    const here={machine:victim.machine,person:victim.id};
    a.emit(n,'program',{...here,parent:'outlook.exe',image:'winword.exe',cmd:'winword invoice-4471.docm'});
    const shell=r.pick(['powershell.exe','powershell.exe','mshta.exe']);
    a.emit(n+.5,'program',{...here,parent:'winword.exe',image:shell,cmd:shell==='mshta.exe'?'mshta start.hta':'powershell -EncodedCommand JABjAD0ATgBlAHcA'});
    a.implant(n+1,victim.machine,victim.id,homes,r.between(4,7));
    a.stage(n,1,`${victim.name} opened the attachment on ${victim.machine}. It installed malware that calls ${homes[0]}.`,victim.machine,homes[0]);
  });
  t=a.step(t,r.between(12,32),n=>a.live(n),(n,at)=>{
    RECON.slice(0,r.whole(3,5)).forEach((cmd,i)=>a.emit(n+i*r.between(.5,1.6),'program',{machine:at.host,person:victim.id,parent:'powershell.exe',image:cmd.split(' ')[0]+'.exe',cmd}));
  });
  t=a.step(t,r.between(10,28),n=>a.live(n),(n,at)=>{
    a.emit(n,'program',{machine:at.host,person:victim.id,parent:'powershell.exe',image:'rundll32.exe',cmd:'read memory of lsass.exe'});
    a.steal(n,victim.id);a.steal(n,admins[0].id);
    a.stage(n,2,`Passwords were read from the memory of ${at.host}, including the IT account ${admins[0].id}.`,admins[0].id,victim.id);
  });
  // With the first IT account locked, it takes longer to find another.
  const stolenAt=t;
  t=a.step(t,r.between(18,42),n=>{
    if(!a.live(n)||!a.up('FILES-1',n))return null;
    if(a.free(admins[0].id,n))return admins[0];
    return n>stolenAt+75&&a.up(neighbour.machine,n)&&a.free(admins[1].id,n)?admins[1]:null;
  },(n,admin)=>{
    const from=a.live(n).host;
    if(admin===admins[1]){
      a.emit(n-9,'program',{machine:neighbour.machine,person:victim.id,parent:'services.exe',image:'remote-shell.exe',cmd:`remote-shell from ${from}`,from});
      a.steal(n-5,admin.id);
      a.stage(n-9,2,`With ${admins[0].id} locked, the attacker moved to ${neighbour.machine} and found the IT account ${admin.id}.`,neighbour.machine,admin.id);
    }
    a.emit(n,'program',{machine:'FILES-1',person:admin.id,parent:'services.exe',image:'remote-shell.exe',cmd:`remote-shell from ${from}`,from});
    a.emit(n+3,'program',{machine:'FILES-1',person:admin.id,parent:'remote-shell.exe',image:'schtasks.exe',cmd:'schtasks /create /tn "Health check"'});
    a.implant(n+4,'FILES-1',admin.id,homes,r.between(5,8));
    a.stage(n,3,`The attacker used ${admin.id} to get onto FILES-1, the shared file server.`,'FILES-1',admin.id);
  });
  const server=n=>w.implants.find(i=>i.host==='FILES-1'&&homeAt(w,i,n));
  t=a.step(t,r.between(20,45),server,n=>a.emit(n,'file',{machine:'FILES-1',person:admins[0].id,op:'opened',count:r.whole(1800,6000),path:'FILES-1/finance, FILES-1/people'}));
  t=a.step(t,r.between(10,25),n=>server(n)&&store.find(s=>a.open(s,n)),(n,to)=>{
    for(let i=0;i<4;i++)a.emit(n+i*4,'network',{machine:'FILES-1',person:admins[0].id,address:to,mb:Math.round(r.between(400,1300))});
    a.stage(n,4,`Finance and staff files were copied from FILES-1 to ${to}.`,to);
  });
  a.step(t,r.between(30,65),server,n=>{
    for(let i=0;i<4;i++)a.emit(n+i*2,'file',{machine:'FILES-1',person:admins[0].id,op:'renamed',count:r.whole(2000,9000),path:'FILES-1/all (new ending .locked)'});
    a.stage(n,5,'The shared files were encrypted and a ransom note was left.');
  });
  return {title:'The fake invoice',entry:'email',first:victim.machine,summary:'A fake supplier invoice installed malware, which led to the file server and then ransomware.'};
}

function mailbox(w){
  const a=new Attack(w,'mailbox'),{r}=a;
  let t=r.between(20,100);
  const ips=[ip(r,'203.0.113'),ip(r,'192.0.2'),ip(r,'203.0.113')],country=r.pick(RISKY),page=a.newAddress(w.odd.pop());
  ips.forEach(x=>{a.newAddress(x);a.touch(x)});
  const finance=r.pick(team('Finance')),victim=r.pick(w.here(people).filter(p=>['Sales','Support','Warehouse','Management'].includes(p.team)));
  // Swapping to a fresh address takes the attacker 20 minutes each time.
  const line=n=>{let ready=0;for(const x of ips){const cut=w.off('address',x,n);if(cut===null)return n>=ready?x:null;ready=Math.max(ready,cut)+20}return null};
  for(const p of [...r.some(people.filter(p=>p!==victim),r.whole(14,24)),victim])a.emit(t+=r.between(.2,.9),'login',{person:p.id,result:'wrong password',country,address:ips[0]});
  t=a.step(t,r.between(6,25),n=>a.free(victim.id,n)&&line(n),(n,from)=>{
    let m=n;
    for(let i=r.whole(5,9);i;i--)a.emit(m+=r.between(.4,1.6),'login',{person:victim.id,result:'phone check refused',country,address:from});
    a.emit(m+1,'login',{person:victim.id,result:'ok',country,address:from});
    a.steal(m+1,victim.id);
    a.stage(m+1,0,`The attacker guessed ${victim.name}'s password, then sent phone checks until one was approved.`,victim.id,from);
  });
  const inside=who=>n=>a.free(who.id,n)&&line(n);
  t=a.step(t,r.between(12,28),inside(victim),(n,from)=>{
    a.emit(n,'cloud',{person:victim.id,op:'inbox rule added',detail:'Delete “password”, “suspicious”, “invoice”',address:from});
    a.stage(n,1,`A hidden rule in ${victim.name}'s mailbox began deleting warnings and replies.`,victim.id);
  });
  t=a.step(t,r.between(15,38),inside(victim),(n,from)=>{
    a.touch(page);
    a.emit(n,'email',{person:finance.id,address:page,sender:victim.id,subject:'Shared document: supplier payments',attachment:'link'});
    a.emit(n+9,'network',{machine:finance.machine,person:finance.id,address:page,mb:.4});
  });
  t=a.step(t,r.between(14,26),n=>a.open(page,n)&&inside(finance)(n),(n,from)=>{
    a.emit(n,'login',{person:finance.id,result:'ok',country,address:from});
    a.steal(n,finance.id);
    a.stage(n,2,`${finance.name} in Finance trusted a message from ${victim.name} and typed their password into a fake page.`,finance.id,page);
  });
  t=a.step(t,r.between(18,40),inside(finance),(n,from)=>{
    for(let i=0;i<3;i++)a.emit(n+i*3,'cloud',{person:finance.id,op:'mailbox downloaded',detail:`${r.whole(300,900)} messages`,address:from});
    a.stage(n,4,`${finance.name}'s mailbox was downloaded, with invoices and supplier contacts.`);
  });
  t=a.step(t,r.between(20,45),inside(finance),(n,from)=>{
    a.emit(n,'cloud',{person:finance.id,op:'supplier bank details changed',detail:w.suppliers[1],address:from});
    a.stage(n,4,`The bank details for ${w.suppliers[1]} were changed to the attacker's account.`);
  });
  // The payment run goes ahead unless the account behind the change has been locked, which makes Finance check it.
  if(t!==null&&t+75<SHIFT){
    const pay=t+r.between(55,75);
    if(a.free(finance.id,pay)){
      w.emit(pay,'cloud',{person:finance.id,op:'supplier payment sent',detail:`${w.suppliers[1]}, $48,200`,address:'10.0.0.1',bad:true});
      a.stage(pay,5,'$48,200 was paid to the attacker.');
    }
  }
  return {title:'The borrowed mailbox',entry:'password',first:victim.id,summary:'A guessed password and a worn-down phone check led to a false payment. No malware was used.'};
}

function shop(w){
  const a=new Attack(w,'shop'),{r}=a,here={machine:'SHOP-1',person:'svc.shop'};
  let t=r.between(20,120);
  const ips=[ip(r,'203.0.113'),ip(r,'192.0.2')],homes=[a.newAddress(w.odd.pop()),a.newAddress(w.odd.pop())],store=[a.newAddress(w.odd.pop()),homes[1]];
  ips.forEach(x=>{a.newAddress(x);a.touch(x)});
  for(let n=r.whole(6,12);n;n--)a.emit(t+=r.between(.05,.5),'web',{machine:'SHOP-1',address:ips[0],path:r.pick(['/.env','/admin.php?id=1%27--','/upload.php']),status:404});
  const line=n=>{const cut=w.off('address',ips[0],n);return a.up('SHOP-1',n)&&(cut===null?ips[0]:n>cut+20&&a.open(ips[1],n)?ips[1]:null)};
  t=a.step(t,r.between(3,15),line,(n,from)=>{
    a.emit(n,'web',{machine:'SHOP-1',address:from,path:'/reviews/photo?file=img.php',status:200});
    a.emit(n+r.between(2,9),'program',{...here,parent:'shop-server',image:'sh',cmd:'sh -c "whoami; uname -a; cat /etc/passwd"'});
    a.stage(n,0,'The attacker uploaded a page disguised as a review photo to the online shop, and it let them run commands.','SHOP-1',from);
  });
  t=a.step(t,r.between(10,24),line,n=>{
    a.emit(n,'network',{...here,address:homes[0],mb:3.2});
    a.emit(n+2,'program',{...here,parent:'sh',image:'crontab',cmd:'crontab: run /tmp/.cache/sync every 5 minutes'});
    a.implant(n+3,'SHOP-1','svc.shop',homes,r.between(4.8,5.2));
    a.stage(n,1,`Malware was installed on SHOP-1. It calls ${homes[0]}.`,'SHOP-1',homes[0]);
  });
  t=a.step(t,r.between(12,30),n=>a.live(n),n=>{
    let m=n;
    for(const x of r.some(Object.values(machine),24))a.emit(m+=r.between(.1,.6),'network',{...here,to:x.id,mb:.1});
  });
  t=a.step(t,r.between(12,30),n=>a.live(n)&&a.free('svc.shop',n)&&a.up('DB-1',n),n=>{
    a.emit(n,'login',{machine:'DB-1',person:'svc.shop',result:'ok',country:HOME,address:'10.0.0.1'});
    a.steal(n,'svc.shop');
    a.stage(n,3,'The shop\'s saved password let the attacker into the customer database, DB-1.','DB-1','svc.shop');
    a.emit(n+6,'file',{machine:'DB-1',person:'svc.shop',op:'opened',count:r.whole(900,3000),path:'DB-1/customers'});
  });
  t=a.step(t,r.between(18,42),n=>a.live(n)&&store.find(s=>a.open(s,n)),(n,to)=>{
    for(let i=0;i<3;i++)a.emit(n+i*4,'network',{...here,address:to,mb:Math.round(r.between(250,900))});
    a.stage(n,4,`Customer records were copied to ${to}.`,to);
  });
  a.step(t,r.between(30,60),n=>a.live(n),n=>{
    a.emit(n,'file',{...here,op:'saved',count:1,path:'SHOP-1/checkout.js'});
    a.stage(n,5,'The checkout page was changed to copy card numbers as customers typed them.');
  });
  return {title:'The review photo',entry:'website',first:'SHOP-1',summary:'A hole in the online shop led to the customer database, then to the checkout page.'};
}

function leaver(w){
  const a=new Attack(w,'leaver'),{r}=a,p=w.leavers[0],here={machine:p.machine,person:p.id},ok=n=>a.up(p.machine,n)&&a.free(p.id,n);
  const store=[a.newAddress(w.odd.pop()),a.newAddress(w.odd.pop())],reply='Just tidying up before I go. Nothing to worry about.';
  let t=r.between(40,170);
  const emit=(n,type,f)=>a.emit(n,type,{...here,...f,why:reply});
  t=a.step(t,0,ok,n=>{
    emit(n,'file',{op:'opened',count:r.whole(400,1500),path:'FILES-1/sales/customers'});
    w.stolen.push({who:p.id,since:n});
    a.stage(n,0,`${p.name}, who is leaving, began collecting customer files that they had no need for.`,p.id,p.machine);
  });
  t=a.step(t,r.between(20,50),ok,n=>{
    emit(n,'cloud',{op:'inbox rule added',detail:'Forward everything to a personal address',address:'10.0.0.1'});
    a.stage(n,1,'A rule began forwarding all of their work email to a personal address.');
  });
  t=a.step(t,r.between(25,55),ok,n=>{
    emit(n,'file',{op:'copied to USB',count:r.whole(200,900),path:'FILES-1/sales/customers'});
    a.stage(n,4,`Customer files were copied to a USB stick on ${p.machine}.`);
  });
  t=a.step(t,r.between(20,60),n=>ok(n)&&store.find(s=>a.open(s,n)),(n,to)=>{
    for(let i=0;i<3;i++)emit(n+i*5,'network',{address:to,mb:Math.round(r.between(250,900))});
    a.stage(n,4,`The customer list and prices were uploaded to ${to}, a private storage site.`,to);
  });
  a.step(t,r.between(35,80),ok,n=>{
    emit(n,'file',{op:'deleted',count:r.whole(500,2000),path:'FILES-1/sales'});
    a.stage(n,5,'The sales team\'s shared folders were deleted.');
  });
  return {title:'The leaver',entry:'insider',first:p.id,summary:'There was no outside attacker. Someone leaving the company took the customer list, then deleted shared folders.'};
}

function update(w){
  const a=new Attack(w,'update'),{r}=a;
  let t=r.between(20,90);
  const homes=[a.newAddress(w.odd.pop()),a.newAddress(w.odd.pop())],store=[a.newAddress(w.odd.pop()),a.newAddress(w.odd.pop())];
  const victims=r.some(w.here(people).filter(p=>p.team!=='IT'),r.whole(3,5)),admin=r.pick(team('IT'));
  for(const p of victims)a.helped(admin,p.machine);
  for(const p of victims){
    const n=t+r.between(0,30);
    a.emit(n,'program',{machine:p.machine,person:p.id,parent:'helpdeck-update.exe',image:'helpdeck-helper.exe',cmd:'helpdeck-helper --silent'});
    a.implant(n+2,p.machine,p.id,homes,r.between(9,14));
  }
  a.stage(t,0,`A trusted remote support program, HelpDeck, installed a poisoned update on ${victims.length} computers.`,...victims.map(p=>p.machine),homes[0]);
  t=a.step(t+30,r.between(20,45),n=>a.live(n),(n,at)=>{
    RECON.slice(0,4).forEach((cmd,i)=>a.emit(n+i*1.3,'program',{machine:at.host,person:machine[at.host].owner,parent:'helpdeck-helper.exe',image:cmd.split(' ')[0]+'.exe',cmd}));
    a.stage(n,1,`The attacker took control of ${at.host} and looked around.`,at.host);
  });
  t=a.step(t,r.between(12,30),n=>a.live(n),(n,at)=>{
    a.emit(n,'program',{machine:at.host,person:machine[at.host].owner,parent:'helpdeck-helper.exe',image:'rundll32.exe',cmd:'read memory of lsass.exe'});
    a.steal(n,admin.id);
    a.stage(n,2,`The IT account ${admin.id} was stolen from the memory of ${at.host}.`,admin.id,at.host);
  });
  t=a.step(t,r.between(15,35),n=>a.live(n)&&a.free(admin.id,n)&&a.up('DC-1',n),n=>{
    a.emit(n,'account',{machine:'DC-1',person:admin.id,op:'added to the admin group',target:victims[1].id});
    a.steal(n,victims[1].id);
    a.stage(n,2,`The attacker made ${victims[1].id} an administrator, as a second way in.`,victims[1].id);
  });
  const who=n=>[admin.id,victims[1].id].find(x=>a.free(x,n));
  t=a.step(t,r.between(15,40),n=>a.live(n)&&a.up('BACKUP-1',n)&&who(n),(n,as)=>{
    const from=a.live(n).host;
    a.emit(n,'program',{machine:'BACKUP-1',person:as,parent:'services.exe',image:'remote-shell.exe',cmd:`remote-shell from ${from}`,from});
    a.implant(n+3,'BACKUP-1',as,homes,r.between(9,14));
    a.stage(n,3,'The attacker moved to BACKUP-1, which holds a copy of everything.','BACKUP-1');
  });
  const server=n=>w.implants.find(i=>i.host==='BACKUP-1'&&homeAt(w,i,n));
  t=a.step(t,r.between(20,45),n=>server(n)&&store.find(s=>a.open(s,n)),(n,to)=>{
    for(let i=0;i<4;i++)a.emit(n+i*4,'network',{machine:'BACKUP-1',person:admin.id,address:to,mb:Math.round(r.between(500,1500))});
    a.stage(n,4,`Backups were copied to ${to}.`,to);
  });
  a.step(t,r.between(25,55),server,n=>{
    a.emit(n,'file',{machine:'BACKUP-1',person:admin.id,op:'deleted',count:r.whole(2000,7000),path:'BACKUP-1/all'});
    a.stage(n,5,'Every backup was deleted, so the company could not have recovered from what came next.');
  });
  return {title:'The poisoned update',entry:'update',first:victims[0].machine,summary:'A program the company trusted was turned against it, and the attacker went for the backups.'};
}

export const STORIES={invoice,mailbox,shop,leaver,update};
export const ENTRIES={email:'A dangerous email',password:'A guessed password',website:'The online shop',insider:'Someone inside the company',update:'A trusted program’s update',none:'There was no break-in'};
