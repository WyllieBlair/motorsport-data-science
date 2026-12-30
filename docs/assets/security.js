// Encrypt a real lap in the browser and redraw its wall from the result.
{
const HEIGHT=.34; // wall height per km/h, as in scripts/build_site.py
const COLOURS=[[74,44,155],[139,112,214],[226,188,214],[237,32,36]];
const still=matchMedia('(prefers-reduced-motion:reduce)');
const $=id=>document.getElementById(id),lap=JSON.parse($('cipher-data').textContent);
const pieces=[...document.querySelectorAll('.walls g')].map(g=>({g,i:+g.style.getPropertyValue('--i'),paths:g.children}));
const low=Math.min(...lap.speed),range=Math.max(...lap.speed)-low;
const plain=Uint8Array.from(lap.speed,s=>Math.round((s-low)/range*255)); // one byte for each reading
let shown=Float64Array.from(plain),frame=0;

const draw=()=>{
  const top=lap.ground.map(([x,y],i)=>[x,(y-(low+shown[i]/255*range)*HEIGHT).toFixed(1)]);
  for(const {g,i,paths} of pieces){
    const [ax,ay]=lap.ground[i],[bx,by]=lap.ground[i+1];
    const at=shown[i]/255*3,k=Math.min(Math.floor(at),2),light=.7+.3*Math.abs(bx-ax)/(Math.hypot(bx-ax,by-ay)||1);
    g.style.setProperty('--c',`rgb(${COLOURS[k].map((c,n)=>Math.round((c+(COLOURS[k+1][n]-c)*(at-k))*light))})`);
    paths[0].setAttribute('d',`M${ax},${ay} ${bx},${by} ${top[i+1]} ${top[i]}Z`);
    paths[1].setAttribute('d',`M${top[i]} ${top[i+1]}`);
  }
};
// Change the wall to new values, one piece after another around the lap.
const show=target=>{
  cancelAnimationFrame(frame);
  if(still.matches){shown=Float64Array.from(target);draw();return}
  const from=shown.slice(),start=performance.now();
  const tick=now=>{
    const t=now-start;
    let moving=false;
    for(let i=0;i<shown.length;i++){
      const f=Math.min(Math.max((t-i*4)/320,0),1);
      if(f<1)moving=true;
      shown[i]=from[i]+(target[i]-from[i])*(1-(1-f)**3);
    }
    draw();
    if(moving)frame=requestAnimationFrame(tick);
  };
  frame=requestAnimationFrame(tick);
};

const say=(status,label,values)=>{$('cipher-status').textContent=status;$('cipher-label').textContent=label;$('cipher-values').textContent=values};
const hex=bytes=>[...bytes.slice(0,8)].map(b=>b.toString(16).padStart(2,'0')).join(' ');
const speeds=bytes=>[...bytes.slice(0,6)].map(b=>Math.round(low+b/255*range)).join(', ');
let key,counter,secret,locked=false;
const run=async(method,raw,data)=>{
  const k=await crypto.subtle.importKey('raw',raw,'AES-CTR',false,[method]);
  return new Uint8Array(await crypto.subtle[method]({name:'AES-CTR',counter,length:64},k,data));
};
const encrypt=async()=>{
  key=crypto.getRandomValues(new Uint8Array(32));counter=crypto.getRandomValues(new Uint8Array(16));
  secret=await run('encrypt',key,plain);
  locked=true;show(secret);
  say('Encrypted in your browser with AES-256 and a new random key. The wall now shows the encrypted speeds.','First encrypted bytes',hex(secret));
  $('cipher-toggle').textContent='Decrypt the lap';$('cipher-wrong').hidden=false;
};
const decrypt=async()=>{
  const lapAgain=await run('decrypt',key,secret);
  locked=false;show(lapAgain);
  say('Decrypted with the right key. Every speed is back, and the lap with it.','First speeds, km/h',speeds(lapAgain));
  $('cipher-toggle').textContent='Encrypt it again';$('cipher-wrong').hidden=true;
};
const wrong=async()=>{
  const near=key.slice(),bit=Math.floor(Math.random()*256);
  near[bit>>3]^=1<<(bit&7);
  const noise=await run('decrypt',near,secret);
  show(noise);
  say('Decrypted with one of the key’s 256 bits changed. Almost right is no help: it is still noise.','First “speeds”, km/h',speeds(noise));
};
if(crypto.subtle){
  $('cipher-toggle').addEventListener('click',()=>locked?decrypt():encrypt());
  $('cipher-wrong').addEventListener('click',wrong);
  // Let visitors see the real lap first, once they reach it.
  new IntersectionObserver((entries,seen)=>{
    if(!entries.at(-1).isIntersecting)return;
    seen.disconnect();
    setTimeout(async()=>{await encrypt();$('cipher-actions').hidden=false},still.matches?0:700);
  },{threshold:.5}).observe(document.querySelector('.lap'));
}
}
