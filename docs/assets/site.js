{
// Motorsport homepage: a car drives the real pole lap at its real speed, and a project lights up as the car reaches its corner.
const still=matchMedia('(prefers-reduced-motion:reduce)').matches;
const lap=document.querySelector('.lap');
if(lap){
  const {every,time,turns,lap:drive}=JSON.parse(document.getElementById('lap-data').textContent),id=name=>document.getElementById(name);
  const rows=[...document.querySelectorAll('.standings li')],marks=[...lap.querySelectorAll('svg a')];
  const legs=[...lap.querySelectorAll('.leg')],now=document.querySelector('.now'),readings=[...now.children];
  const NEAR=1.3; // seconds either side of a corner
  let t=0,near=-1,pointed=-1,lit=-1,held=false;
  // The last reading stays up until the next corner, so there is time to read it.
  const light=()=>{
    const n=pointed<0?near:pointed;
    if(n===lit)return;
    lit=n;
    for(const set of[rows,marks,legs])set.forEach((e,i)=>e.classList.toggle('on',i===n));
    if(n>=0&&!held)readings.forEach((e,i)=>{e.hidden=i!==n});
  };
  // Pointing at a project, or reaching it with the keyboard, shows it straight away.
  for(const set of[rows,marks])set.forEach((e,n)=>{
    const point=on=>{pointed=on?n:-1;light()};
    e.addEventListener('pointerenter',p=>{if(p.pointerType==='mouse')point(true)});
    e.addEventListener('pointerleave',()=>point(false));
    e.addEventListener('focusin',()=>{if(e.querySelector(':focus-visible'))point(true)});
    e.addEventListener('focusout',()=>point(false));
  });
  // The reading must not change under someone about to press its link.
  for(const[name,on]of[['pointerenter',true],['pointerleave',false],['focusin',true],['focusout',false]])now.addEventListener(name,()=>{held=on});

  const car=id('car'),button=id('drive'),line=(a,b)=>{const l=document.createElementNS('http://www.w3.org/2000/svg','line');id('driven').append(l);join(l,a,b);return l};
  const join=(l,a,b)=>{['x1','y1','x2','y2'].forEach((k,i)=>l.setAttribute(k,(i<2?a:b)[i%2]));l.classList.toggle('braking',a[3]>0)};
  const steps=drive.slice(1).map((b,i)=>line(drive[i],b)),tip=line(drive[0],drive[0]);
  let done=0,told=-1,last=0,frame=0,seen=true,playing=!still;
  const paint=n=>{for(;done<n;done++)steps[done].classList.add('done');while(done>n)steps[--done].classList.remove('done')};
  const draw=()=>{
    const f=Math.min(t/every,steps.length-.001),i=Math.floor(f),a=drive[i],b=drive[i+1],here=[0,1,2].map(k=>a[k]+(f-i)*(b[k]-a[k]));
    car.setAttribute('cx',here[0]);car.setAttribute('cy',here[1]);
    paint(i);join(tip,a,here);
    if(Math.abs(t-told)>.08){
      told=t;id('speed').textContent=`${Math.round(here[2])} km/h`;id('clock').textContent=`${Math.floor(t/60)}:${(t%60).toFixed(1).padStart(4,'0')}`;
      near=turns.reduce((best,at,n)=>Math.abs(at-t)<Math.abs(turns[best]-t)?n:best,0);
      if(near>=rows.length||Math.abs(turns[near]-t)>NEAR)near=-1;
      light();
    }
  };
  const tick=ms=>{t=(t+Math.min(Math.max(ms-last,0)/1000,.1))%time;last=ms;draw();frame=requestAnimationFrame(tick)};
  const run=()=>{cancelAnimationFrame(frame);if(playing&&seen){last=performance.now();frame=requestAnimationFrame(tick)}};
  const label=()=>{button.textContent=playing?'Pause':'Play lap'};
  button.addEventListener('click',()=>{playing=!playing;label();run()});
  new IntersectionObserver(([e])=>{seen=e.isIntersecting;run()}).observe(lap); // rest while it is off the screen
  button.hidden=id('red').hidden=false;
  draw();label();
  if(still)paint(steps.length); // the whole lap, already driven
}

// A link to a piece of work under way opens it.
const opened=()=>{const target=/^#work-\d+$/.test(location.hash)&&document.querySelector(location.hash);if(target)target.open=true};
addEventListener('hashchange',opened);opened();

// Cyber security homepage: filter the rows, and choose one to see its details and bytes.
const capture=document.querySelector('.capture');
if(capture){
  const get=s=>capture.querySelector(s),rows=[...capture.querySelectorAll('.packets li')],details=[...capture.querySelectorAll('article')];
  const find=get('#find'),bytes=get('.bytes');
  const dump=part=>{ // the chosen text as a capture shows it: place, hex, characters
    const data=new TextEncoder().encode(part),wide=16;
    bytes.replaceChildren(...Array.from({length:Math.ceil(data.length/wide)},(_,r)=>{
      const some=[...data.slice(r*wide,(r+1)*wide)],line=document.createElement('span');
      line.textContent=`${(r*wide).toString(16).padStart(4,'0')}  ${some.map(b=>b.toString(16).padStart(2,'0')).join(' ').padEnd(wide*3)} ${some.map(b=>b>31&&b<127?String.fromCharCode(b):'.').join('')}\n`;
      return line;
    }));
  };
  const choose=n=>{
    rows.forEach((r,i)=>r.classList.toggle('on',i===n));details.forEach((d,i)=>{d.hidden=i!==n});
    dump(rows[n].querySelector('p').textContent);
    if(!still)[...bytes.children].forEach((line,i)=>line.animate({opacity:[0,1]},{duration:120,delay:i*45,fill:'backwards'}));
  };
  rows.forEach((row,n)=>{row.addEventListener('click',()=>choose(n));row.addEventListener('focusin',()=>choose(n))});
  const show=()=>{
    const words=find.value.toLowerCase().split(/\s+/).map(w=>w.replace(/s$/,'')).filter(Boolean); // emails finds email
    for(const row of rows)row.hidden=!words.every(w=>`${row.dataset.about} ${row.textContent}`.toLowerCase().includes(w));
    const left=rows.filter(r=>!r.hidden);
    find.className=words.length?left.length?'found':'missed':'';
    get('.none').hidden=left.length>0;
    get('#shown').textContent=`Projects: ${rows.length}, shown: ${left.length}`;
    if(left.length&&rows.find(r=>r.classList.contains('on')).hidden)choose(rows.indexOf(left[0]));
  };
  get('.filter').hidden=false;find.addEventListener('input',show);
  choose(0);show(); // the browser may bring back an earlier filter
  if(!still)rows.forEach((row,i)=>row.animate({opacity:[0,1]},{duration:140,delay:80+i*70,fill:'backwards'})); // rows arrive like captured traffic
}

// On a wide screen there is room for the contents of a project page to stay open.
if(matchMedia('(min-width:1000px)').matches)for(const list of document.querySelectorAll('.contents'))list.open=true;

// On a phone, the race and driver menus fold into one line that says what is chosen.
for(const picker of document.querySelectorAll('.title form,.title .picks,#f1')){
  const menus=[...picker.querySelectorAll('select')];
  if(menus.length<2)continue;
  const button=document.createElement('button'),text=document.createElement('span'),change=document.createElement('b');
  button.type='button';button.className='choice';button.append(text,change);
  const show=()=>{
    const open=picker.classList.contains('open'),names=menus.map(m=>m.selectedOptions[0]?.textContent).filter(Boolean);
    text.textContent=names.join(', ')||'Loading the choices…';change.textContent=open?'Done':'Change';
    button.hidden=picker.hidden;button.setAttribute('aria-expanded',open);
  };
  button.addEventListener('click',()=>{picker.classList.toggle('open');show()});
  picker.addEventListener('change',()=>setTimeout(show));
  // The menus are filled, and a race appears, some time after the page opens.
  new MutationObserver(show).observe(picker,{childList:true,subtree:true,attributeFilter:['hidden']});
  new MutationObserver(show).observe(document.querySelector('main'),{subtree:true,attributeFilter:['hidden']});
  picker.classList.add('picker');picker.before(button);show();
}

// Links to a folded section of a project page open it first.
const parts=[...document.querySelectorAll('.part')];
if(parts.length){
  const reveal=()=>{
    let id='';
    try{id=decodeURIComponent(location.hash.slice(1))}catch{} // a broken link must not stop the rest of the page
    const target=document.getElementById(id),part=target?.closest('.part');
    if(part&&!part.open){part.open=true;target.scrollIntoView()}
  };
  addEventListener('hashchange',reveal);
  document.querySelector('.contents').addEventListener('click',()=>setTimeout(reveal));
  addEventListener('beforeprint',()=>parts.forEach(p=>{p.open=true}));
  const all=document.createElement('button');
  all.type='button';all.className='unfold';
  const label=()=>{all.textContent=parts.every(p=>p.open)?'Close the extra sections':'Open every section'};
  all.addEventListener('click',()=>{const open=!parts.every(p=>p.open);parts.forEach(p=>{p.open=open});label()});
  parts.forEach(p=>p.addEventListener('toggle',label));
  document.querySelector('.contents').append(all);label();reveal();
}

// Mark the section being read in the project page's contents list.
const links=[...document.querySelectorAll('.contents a')];
if(links.length){
  const heads=links.map(a=>document.getElementById(a.hash.slice(1)));
  const mark=()=>{
    const atEnd=innerHeight+scrollY>=document.documentElement.scrollHeight-4;
    const now=atEnd?heads.length-1:heads.findLastIndex(h=>h.getBoundingClientRect().top<140);
    links.forEach((a,i)=>{if(i===now)a.setAttribute('aria-current','true');else a.removeAttribute('aria-current')});
  };
  addEventListener('scroll',mark,{passive:true});
  mark();
}
}
