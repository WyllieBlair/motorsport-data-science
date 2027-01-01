{
// Motorsport homepage: a dot drives the real pole lap at its real speed, and a project lights up as it reaches its corner.
const still=matchMedia('(prefers-reduced-motion:reduce)').matches,EASE='cubic-bezier(.2,.8,.2,1)';
const lap=document.querySelector('.lap');
if(lap){
  const {every,time,turns,lap:drive}=JSON.parse(document.getElementById('lap-data').textContent),id=name=>document.getElementById(name);
  const rows=[...document.querySelectorAll('.standings li')],marks=[...lap.querySelectorAll('svg a')];
  const legs=[...lap.querySelectorAll('.leg')],now=document.querySelector('.at-corner'),readings=[...now.children];
  const NEAR=1.3; // seconds either side of a corner
  let t=0,near=-1,pointed=-1,lit=-1,held=false;
  // On a small screen the last reading stays up until the next corner, so there is time to read it.
  const light=()=>{
    const n=pointed<0?near:pointed;
    if(n===lit)return;
    lit=n;
    for(const set of[rows,marks,legs])set.forEach((e,i)=>e.classList.toggle('on',i===n));
    if(n<0||held||!readings[n].hidden)return;
    readings.forEach((e,i)=>{e.hidden=i!==n});
    if(!still)readings[n].animate({opacity:[0,1],translate:['48px 0','0 0']},{duration:450,easing:EASE});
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

  const car=id('car');
  let told=-1,last=0,frame=0,seen=true;
  const draw=()=>{
    const at=f=>{const g=Math.max(0,Math.min(f,drive.length-1.001)),i=Math.floor(g),a=drive[i],b=drive[i+1];return[a[0]+(g-i)*(b[0]-a[0]),a[1]+(g-i)*(b[1]-a[1])]};
    const[x,y]=at(t/every);
    car.setAttribute('cx',x);car.setAttribute('cy',y);
    if(Math.abs(t-told)>.08){
      told=t;
      near=turns.reduce((best,at,n)=>Math.abs(at-t)<Math.abs(turns[best]-t)?n:best,0);
      if(near>=rows.length||Math.abs(turns[near]-t)>NEAR)near=-1;
      light();
    }
  };
  const tick=ms=>{t=(t+Math.min(Math.max(ms-last,0)/1000,.1))%time;last=ms;draw();frame=requestAnimationFrame(tick)};
  const run=()=>{cancelAnimationFrame(frame);if(!still&&seen){last=performance.now();frame=requestAnimationFrame(tick)}};
  new IntersectionObserver(([e])=>{seen=e.isIntersecting;run()}).observe(lap); // rest while it is off the screen
  draw();
}

// Sliders are shift lights: blocks that climb and light up. A short scale gets one block for each step it can take, and a
// long one as many as fit. Sliders laid over a chart (.trace, .scope-strip) keep out of its way.
{
  const held=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value'),LOW=.27; // height of the first block, out of 1
  const shapes=new Map();
  const shape=n=>{
    if(!shapes.has(n)){
      const bars=Array.from({length:n},(_,i)=>{const h=100*(LOW+(1-LOW)*i/(n-1));return`M${10*i+1} 100v${-h.toFixed(1)}h8v${h.toFixed(1)}z`}).join('');
      shapes.set(n,`url("data:image/svg+xml,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${10*n} 100" preserveAspectRatio="none"><path d="${bars}"/></svg>`)}")`);
    }
    return shapes.get(n);
  };
  for(const slider of document.querySelectorAll('input[type=range]')){
    if(slider.closest('.trace,.scope-strip'))continue;
    let drawn='';
    const draw=()=>{
      const low=+slider.min||0,span=(slider.max===''?100:+slider.max)-low,wide=slider.clientWidth;
      if(!wide||!(span>0))return;
      const steps=Math.round(span/(+slider.step||1)),most=Math.max(12,Math.round(wide/13));
      const n=Math.max(2,Math.min(steps+1,most,90)),at=Math.round((held.get.call(slider)-low)/span*(n-1));
      if(drawn===`${n} ${at}`)return;
      drawn=`${n} ${at}`;
      for(const[name,value]of[['--blocks',shape(n)],['--from',`${100*at/n}%`],['--to',`${100*(at+1)/n}%`]])slider.style.setProperty(name,value);
    };
    slider.classList.add('lights');
    slider.addEventListener('input',draw);
    // A page's own script moves its sliders too, and that makes no event.
    Object.defineProperty(slider,'value',{configurable:true,enumerable:true,get(){return held.get.call(this)},set(v){held.set.call(this,v);draw()}});
    new MutationObserver(draw).observe(slider,{attributeFilter:['min','max','step']});
    new ResizeObserver(draw).observe(slider);
  }
}

// While a tool waits for its data, grey blocks stand where its parts will be (.skeleton in site.css).
const said=document.querySelector('p#message');
if(said){
  const check=()=>said.classList.toggle('busy',!said.hidden&&/^(Loading|Reading)/.test(said.textContent));
  new MutationObserver(check).observe(said,{childList:true,characterData:true,subtree:true,attributes:true,attributeFilter:['hidden']});check();
}

// A link to a piece of work under way opens it.
const opened=()=>{const target=/^#work-\d+$/.test(location.hash)&&document.querySelector(location.hash);if(target)target.open=true};
addEventListener('hashchange',opened);opened();

// Cyber security homepage: filter the rows, and choose one to see its details. Until a visitor chooses, it goes through them itself.
const capture=document.querySelector('.capture');
if(capture){
  const get=s=>capture.querySelector(s),rows=[...capture.querySelectorAll('.packets li')],details=[...capture.querySelectorAll('article')];
  const find=get('#find'),list=get('.packets ol'),button=get('#tour');
  const slabs=[...document.querySelectorAll('.slab')].reverse(); // drawn from the bottom of the rack up
  let on=0,timer=0,touring=!still,seen=false;
  const mark=()=>{list.style.setProperty('--at',rows[on].offsetTop+'px');list.style.setProperty('--tall',rows[on].offsetHeight+'px')};
  const choose=n=>{
    if(n!==on&&!still)details[n].animate({opacity:[0,1],translate:['48px 0','0 0']},{duration:450,easing:EASE});
    on=n;
    rows.forEach((r,i)=>r.classList.toggle('on',i===n));details.forEach((d,i)=>{d.hidden=i!==n});slabs.forEach((s,i)=>s.classList.toggle('on',i===n));
    mark();
  };
  const next=()=>{const left=rows.flatMap((r,i)=>r.hidden?[]:i);if(left.length)choose(left.find(i=>i>on)??left[0])};
  const run=()=>{clearInterval(timer);if(touring&&seen)timer=setInterval(next,4000);button.textContent=touring?'Pause':'Play'};
  const stop=()=>{if(touring){touring=false;run()}};
  rows.forEach((row,n)=>{for(const act of['click','focusin'])row.addEventListener(act,()=>{stop();choose(n)})});
  slabs.forEach((slab,n)=>slab.addEventListener('click',()=>{if(!rows[n].hidden){stop();choose(n)}}));
  get('.details').addEventListener('pointerenter',stop);get('.details').addEventListener('focusin',stop); // never change what someone is reading
  button.addEventListener('click',()=>{touring=!touring;run();if(touring)next()});
  const show=()=>{
    const was=rows.map(r=>r.hidden?null:r.getBoundingClientRect().top);
    const words=find.value.toLowerCase().split(/\s+/).map(w=>w.replace(/s$/,'')).filter(Boolean); // emails finds email
    for(const row of rows)row.hidden=!words.every(w=>`${row.dataset.about} ${row.textContent}`.toLowerCase().includes(w));
    slabs.forEach((s,i)=>s.classList.toggle('out',rows[i].hidden));
    const left=rows.filter(r=>!r.hidden);
    find.className=words.length?left.length?'found':'missed':'';
    get('.none').hidden=left.length>0;list.hidden=!left.length;
    get('#shown').textContent=`Projects: ${rows.length}, shown: ${left.length}`;
    if(left.length)choose(rows[on].hidden?rows.indexOf(left[0]):on);
    if(!still)rows.forEach((row,i)=>{ // the rows that are left slide together
      if(row.hidden)return;
      const moved=was[i]===null?null:was[i]-row.getBoundingClientRect().top;
      if(moved===null)row.animate({opacity:[0,1]},{duration:300});
      else if(moved)row.animate({translate:[`0 ${moved}px`,'0 0']},{duration:400,easing:EASE});
    });
  };
  get('.filter').hidden=button.hidden=false;
  find.addEventListener('input',()=>{stop();show()});
  list.classList.add('marked');
  show(); // the browser may bring back an earlier filter
  new ResizeObserver(mark).observe(list);
  new IntersectionObserver(([e])=>{seen=e.isIntersecting;run()}).observe(capture);
}

// What moves as it comes into view, once each. Nothing is hidden without this script.
if(!still){
  // Runs `move` for each of `parts` as it is reached, with its place among those that are reached together.
  const reach=(parts,move)=>{
    const later=new IntersectionObserver(all=>all.filter(e=>e.isIntersecting).forEach(({target},i)=>{later.unobserve(target);move(target,i)}));
    let first=0;
    for(const part of parts){ // those on the first screen start before it is drawn, so they never flash
      const box=part.getBoundingClientRect();
      if(box.height&&box.top<innerHeight&&box.bottom>0)move(part,first++);else later.observe(part);
    }
  };
  const all=s=>document.querySelectorAll(s),from=(x,y,ms=600)=>(e,i)=>e.animate({opacity:[0,1],translate:[`${x}px ${y}px`,'0 0']},{duration:ms,delay:Math.min(i,10)*45,easing:EASE,fill:'backwards'});
  // Titles rise a word at a time. A title that grew out of the link that was pressed has moved enough.
  const grown='onpagereveal'in window&&self.navigation?.activation?.from?.url?.startsWith(location.origin);
  const rise=title=>{
    if(title.children.length||!title.textContent.trim())return;
    const words=title.textContent.trim().split(/\s+/).map(w=>{const e=document.createElement('span');e.textContent=w;e.style.display='inline-block';return e});
    const text=title.textContent;
    title.replaceChildren(...words.flatMap((w,i)=>i?[' ',w]:[w]));
    const moves=words.map((w,i)=>w.animate({clipPath:['inset(-10% -5% 100%)','inset(-10% -5% -25%)'],translate:['0 .7em','0 0']},{duration:700,delay:i*110,easing:EASE,fill:'backwards'}));
    moves.at(-1).finished.then(()=>{if(title.contains(words[0]))title.textContent=text});
  };
  if(!grown)reach(all('h1'),rise);
  reach(all('.home h2:not(.unseen)'),rise);
  // Project slabs come in from their own side of the track. On a phone that is as each is scrolled to.
  const wide=matchMedia('(min-width:1101px)').matches;
  reach(all('.standings li'),(e,i)=>from(wide&&e.style.getPropertyValue('--side')?90:-90,0)(e,i%8));
  reach(all('.packets li'),from(-60,0,500));
  reach(all('.tools li'),from(-60,0));
  reach(all('.steps .on'),(e,i)=>e.animate({transform:['scaleX(0)','none']},{duration:300,delay:300+i*160,easing:EASE,fill:'backwards'}).effect.target.style.transformOrigin='0 0');
  reach(all('.about,.work>div,.reading,.pager a,article.panel>h2,.parts>.part,.closing>section'),from(0,40));
  reach(all('article.panel .scroll tbody tr'),from(-30,0,450));
  // The rack is stacked from the bottom up, and a line drawing is drawn a stroke at a time, then filled in and labelled.
  document.querySelectorAll('.slab').forEach((e,i)=>e.animate({opacity:[0,1],translate:['0 -70px','0 0']},{duration:450,delay:200+i*90,easing:EASE,fill:'backwards'}));
  reach(all('.sheet'),e=>{
    const late=(part,delay)=>part.animate({opacity:[0,1]},{duration:400,delay,fill:'backwards'});
    for(const svg of e.children)svg.querySelectorAll('.pen').forEach((p,i)=>p.animate({strokeDasharray:['1','1'],strokeDashoffset:[1,0],fillOpacity:[0,0,1]},{duration:900,delay:i*70,easing:'ease-in-out',fill:'backwards'}));
    for(const svg of e.children)svg.querySelectorAll('text,circle').forEach((p,i)=>late(p,900+i*50));
  });
  // Charts and pictures are drawn from left to right.
  reach(all('.panel img'),e=>e.animate({clipPath:['inset(0 100% 0 0)','inset(0)']},{duration:1100,easing:'cubic-bezier(.4,0,.2,1)'}));
  // On an interactive page the panels rise as the data arrives, and a new answer settles into place.
  const watch=new MutationObserver(all=>{
    for(const{target}of all)if(!target.hidden&&target.id!=='message')[...target.children].slice(0,6).forEach((e,i)=>e.animate({opacity:[0,1],translate:['0 16px','0 0']},{duration:450,delay:i*80,easing:'cubic-bezier(.2,.8,.2,1)',fill:'backwards'}));
  });
  for(const part of document.querySelectorAll('main>div[id][hidden]'))watch.observe(part,{attributeFilter:['hidden']});
  for(const answer of document.querySelectorAll('main h2[aria-live]')){
    let last=0,said=answer.textContent;
    new MutationObserver(()=>{ // not when it says the same again, or while a slider is being dragged
      if(answer.textContent===said)return;
      said=answer.textContent;
      const now=performance.now(),quiet=now-last>500;last=now;
      if(quiet)answer.animate({opacity:[.2,1],translate:['0 6px','0 0']},{duration:300,easing:'ease-out'});
    }).observe(answer,{childList:true,characterData:true,subtree:true});
  }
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

// The title of the project or tool that is pressed grows into the title of its page, where the browser can do that.
let pressed=null;
addEventListener('click',e=>{pressed=e.target.closest?.('.standings a,.packets h3 a,.at-corner b a,.tools a')});
addEventListener('pageswap',e=>{
  const title=document.querySelector('h1');
  if(!e.viewTransition||!title)return;
  for(const old of document.querySelectorAll('.grows'))old.classList.remove('grows');
  const words=pressed?.closest('h3,b,p')??pressed;
  title.classList.toggle('stays',!!words);words?.classList.add('grows'); // left in place, so that going back shrinks it again
});
}
