// The animated switch between the motorsport and cyber security sides of the site.
// A real lap's speed rises across the screen, is scrambled into random bytes that
// cover the page, then falls away on the other side. Going back plays it in reverse.
// It loads in the head, so the new page is covered before it is first drawn.
{
// Speeds around the homepage lap, from 0 (slowest) to 99, in scripts/templates/hero-lap.json.
const LAP=[59,72,78,21,2,21,52,75,89,97,95,86,89,94,96,94,93,92,89,61,31,38,47,55,64,61,29,19,37,49,51,67,75,78,76,73,72,73,74,61,40,45,48,54,45,41,62,73,81,88,96,98,93,89,83,80,81,82,25,3,0,15,45,51];
const COLOURS=[[15,90,108],[95,167,181],[239,220,174],[242,166,26]]; // slow to fast, as on the homepage
const COVERED=1050,END=1850,KEY='portfolio-switch';
const still=matchMedia('(prefers-reduced-motion:reduce)');
const clamp=x=>Math.min(Math.max(x,0),1),ease=x=>1-(1-clamp(x))**3,mix=(a,b,f)=>a+(b-a)*f;
const random=(a,b)=>{const x=Math.sin(a*127.1+b*311.7)*43758.5453;return x-Math.floor(x)}; // the same on both pages
const colour=speed=>{
  const at=speed*(COLOURS.length-1),i=Math.min(Math.floor(at),COLOURS.length-2);
  return `rgb(${COLOURS[i].map((c,k)=>Math.round(mix(c,COLOURS[i+1][k],at-i)))})`;
};

const cover=()=>{
  const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d');
  const width=innerWidth,height=innerHeight,scale=Math.min(devicePixelRatio,2);
  canvas.className='switch-cover';canvas.setAttribute('aria-hidden','true');
  canvas.width=width*scale;canvas.height=height*scale;ctx.scale(scale,scale);
  ctx.textAlign='center';ctx.textBaseline='middle';
  const count=Math.max(Math.round(width/30),14),step=width/count,rows=Math.ceil(height/step);
  document.documentElement.append(canvas);
  const draw=(t,now)=>{
    ctx.clearRect(0,0,width,height);
    ctx.font=`600 ${Math.round(step*.44)}px Montserrat,system-ui,sans-serif`;
    const beat=Math.floor(now/80);
    for(let c=0;c<count;c++){
      const x=c/(count-1),at=x*(LAP.length-1),i=Math.min(Math.floor(at),LAP.length-2);
      const speed=mix(LAP[i],LAP[i+1],at-i)/99,scrambleAt=600+random(c,1)*220;
      let tall=(.1+.62*speed)*ease((t-x*380)/240);
      tall=mix(tall,1.01,ease((t-scrambleAt)/200));
      tall*=1-clamp((t-COVERED-60-random(c,2)*380)/320)**2;
      const top=height*(1-tall);
      if(tall<=0)continue;
      const scrambled=t>scrambleAt;
      const shade=scrambled?random(c,t<COVERED-60?beat+9:3):speed;
      ctx.fillStyle=colour(shade);ctx.fillRect(c*step,top,step+1,height-top);
      ctx.fillStyle='#f8f8ff';ctx.fillRect(c*step,top,step+1,3);
      if(!scrambled)continue;
      ctx.fillStyle=shade<.3?'#f8f8ff':'#001f27';
      for(let r=Math.floor(top/step);r<rows;r++){
        const y=(r+.5)*step;
        if(y<top+step*.3)continue;
        const byte=Math.floor(random(c+r*61,random(r,c)<.25?beat:0)*256); // a quarter keep changing
        ctx.fillText(byte.toString(16).padStart(2,'0'),(c+.5)*step,y);
      }
    }
  };
  return {canvas,draw};
};

const play=(from,to,done,hold)=>{
  const {canvas,draw}=cover();
  let start=0,ready=!hold,finished=false;
  draw(from,0);
  hold?.then(()=>{ready=true});
  const tick=now=>{
    if(!canvas.isConnected)return;
    if(!start&&ready)start=now;
    const gone=start?now-start:0,t=from<to?Math.min(from+gone,to):Math.max(from-gone,to);
    draw(t,now);
    if(t===to&&!finished){finished=true;done(canvas)}
    requestAnimationFrame(tick); // keeps moving until the next page is ready
  };
  requestAnimationFrame(tick);
};

const skipFade=e=>{e.viewTransition?.ready.catch(()=>{});e.viewTransition?.skipTransition()};
let leaving=false;
document.addEventListener('click',e=>{
  const link=e.target.closest?.('.portfolio-switch');
  if(!link||still.matches||e.button||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;
  try{sessionStorage.setItem(KEY,JSON.stringify({href:link.href,to:link.dataset.to,at:Date.now()}))}catch{return}
  e.preventDefault();
  if(leaving)return;
  leaving=true;
  addEventListener('pageswap',skipFade,{once:true});
  const fetchEarly=document.createElement('link');
  fetchEarly.rel='prefetch';fetchEarly.href=link.href;document.head.append(fetchEarly);
  play(link.dataset.to==='security'?0:END,COVERED,()=>{location.href=link.href});
});
addEventListener('pageshow',e=>{ // the Back button can bring back a page that was left covered
  if(!e.persisted)return;
  leaving=false;
  document.querySelectorAll('.switch-cover').forEach(c=>c.remove());
});

let arriving=null;
try{arriving=JSON.parse(sessionStorage.getItem(KEY));sessionStorage.removeItem(KEY)}catch{}
if(arriving&&arriving.href===location.href&&Date.now()-arriving.at<15000&&!still.matches){
  addEventListener('pagereveal',skipFade,{once:true});
  document.documentElement.classList.add('switching');
  const loaded=new Promise(resolve=>document.addEventListener('DOMContentLoaded',resolve,{once:true}));
  play(COVERED,arriving.to==='security'?END:0,canvas=>{
    canvas.remove();document.documentElement.classList.remove('switching');
  },loaded);
}
}
