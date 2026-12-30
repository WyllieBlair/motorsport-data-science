{
const still=matchMedia('(prefers-reduced-motion:reduce)');
for(const menu of document.querySelectorAll('.menu')){
  document.addEventListener('click',e=>{if(!menu.contains(e.target))menu.open=false});
  document.addEventListener('keydown',e=>{
    if(e.key==='Escape'&&menu.open){menu.open=false;menu.querySelector('summary').focus()}
  });
}

// On a phone, long lists on the homepage start with one project and a button for the rest.
for(const list of document.querySelectorAll('.rows')){
  const count=list.querySelectorAll('li').length;
  if(count<2)continue;
  const more=document.createElement('button');
  more.type='button';more.className='more';more.textContent=count===2?'Show both projects':`Show all ${count} projects`;
  more.addEventListener('click',()=>{list.classList.remove('folded');list.querySelector('li:nth-child(2) a')?.focus({preventScroll:true})});
  list.classList.add('folded');list.append(more);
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

// Drive the car around the homepage lap in real time.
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
