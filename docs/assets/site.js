{
const still=matchMedia('(prefers-reduced-motion:reduce)');

// The decision at the top of a homepage: choose first, then see what the model says.
const moment=document.querySelector('.moment');
if(moment){
  const calls=moment.querySelector('.calls'),verdict=moment.querySelector('.verdict');
  calls.hidden=false;verdict.hidden=true;
  calls.addEventListener('click',e=>{
    const call=e.target.dataset.call;
    if(!call)return;
    verdict.querySelectorAll('[data-call]').forEach(s=>{s.hidden=s.dataset.call!==call});
    calls.hidden=true;verdict.hidden=false;verdict.focus({preventScroll:true});
  });
}

// Search the projects, and on the full list show only the ones with something to try.
const find=document.getElementById('find');
if(find){
  const rows=[...document.querySelectorAll('.board li')],only=document.getElementById('only-tools');
  const none=document.querySelector('.none');
  find.closest('.search').hidden=false;
  if(only)only.closest('.only').hidden=false;
  if(rows.length){
    const show=()=>{
      const words=find.value.toLowerCase().split(/\s+/).map(w=>w.replace(/s$/,'')).filter(Boolean); // tyres finds tyre
      for(const row of rows){
        const text=`${row.dataset.about} ${row.textContent} ${row.closest('.board').querySelector('h2').textContent}`.toLowerCase();
        row.hidden=only?.checked&&!row.querySelector('.try')||!words.every(w=>text.includes(w));
      }
      for(const board of document.querySelectorAll('.board'))board.hidden=!board.querySelector('li:not([hidden])');
      none.hidden=rows.some(row=>!row.hidden);
    };
    const linked=()=>{
      let asked='';
      try{asked=decodeURIComponent(location.hash.match(/^#find=(.*)/)?.[1]??'')}catch{} // a broken link searches for nothing
      if(asked)find.value=asked;
      if(only&&location.hash==='#try')only.checked=true;
      show();
    };
    find.addEventListener('input',show);only?.addEventListener('change',show);addEventListener('hashchange',linked);
    document.querySelector('.topics .course')?.addEventListener('click',()=>{find.value='';only.checked=false;show()});
    linked();
  }else find.addEventListener('keydown',e=>{ // the motorsport homepage sends a search to the full list
    if(e.key==='Enter'&&find.value.trim())location.href=`projects/#find=${encodeURIComponent(find.value.trim())}`;
  });
}

// On a wide screen there is room for the side lists of a project page to stay open.
if(matchMedia('(min-width:821px)').matches)for(const list of document.querySelectorAll('.course,.contents'))list.open=true;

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

// Drive the car around the lap on the lap comparison page in real time.
const lap=document.getElementById('lap-data')?.closest('.lap'); // other pages use the id "lap" too
if(lap){
  const data=JSON.parse(document.getElementById('lap-data').textContent);
  const $=id=>document.getElementById(id),part=name=>lap.querySelector(name);
  const steps=data.speed.length-1,PAUSE=3,TRAIL=8;
  const car=part('.car'),trail=part('.trail'),post=part('.post'),dot=part('.dot'),glow=part('.glow');
  let time=0,last=0,frame=0,visible=false,playing=!still.matches;
  const mix=(a,b,f)=>a+(b-a)*f;
  const draw=()=>{
    const at=Math.min(time/data.seconds,1)*steps,i=Math.min(Math.floor(at),steps-1),f=at-i;
    const point=list=>[mix(list[i][0],list[i+1][0],f),mix(list[i][1],list[i+1][1],f)];
    const [x,y]=point(data.ground),[tx,ty]=point(data.top);
    for(const c of [dot,glow]){c.setAttribute('cx',x);c.setAttribute('cy',y)}
    post.setAttribute('x1',x);post.setAttribute('y1',y);post.setAttribute('x2',tx);post.setAttribute('y2',ty);
    trail.setAttribute('points',[...data.top.slice(Math.max(0,i-TRAIL),i+1),[tx,ty]].join(' '));
    $('lap-speed').textContent=Math.round(mix(data.speed[i],data.speed[i+1],f));
    $('lap-gear').textContent=data.gear[i];
    const s=Math.min(time,data.seconds);
    $('lap-time').textContent=`${Math.floor(s/60)}:${(s%60).toFixed(3).padStart(6,'0')}`;
  };
  const tick=now=>{
    time+=Math.min(Math.max(now-last,0)/1000,.1);last=now;
    if(time>data.seconds+PAUSE)time=0;
    draw();frame=requestAnimationFrame(tick);
  };
  const update=()=>{
    cancelAnimationFrame(frame);
    $('lap-play').textContent=playing?'Pause':'Play lap';
    if(!playing||!visible)return;
    car.removeAttribute('hidden');
    lap.querySelectorAll('.readout [hidden]').forEach(e=>{e.hidden=false});
    last=performance.now();frame=requestAnimationFrame(tick);
  };
  $('lap-play').hidden=false;
  $('lap-play').addEventListener('click',()=>{playing=!playing;update()});
  new IntersectionObserver(entries=>{visible=entries.at(-1).isIntersecting;update()}).observe(lap);
}
}
