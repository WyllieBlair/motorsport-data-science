// The animated switch between the motorsport and cyber security sides of the site.
// To cyber security: the words on the page turn into ciphertext, a padlock's key is
// found one byte at a time, and the view flies through the open keyhole.
// To motorsport: cars line up on a grid, five red lights come on and go out, and each
// car pulls the track off the new page behind it.
// It loads in the head, so the new page is covered before it is first drawn.
{
const NAVY='#001f27',TEAL='#025f73',PALE='#5fa7b5',SAND='#efdcae',SUNSET='#f2a61a',WHITE='#f8f8ff';
const KEY='portfolio-switch';
const still=matchMedia('(prefers-reduced-motion:reduce)');
const clamp=x=>Math.min(Math.max(x,0),1),ease=x=>1-(1-clamp(x))**3,mix=(a,b,f)=>a+(b-a)*f;
const random=(a,b)=>{const x=Math.sin(a*127.1+b*311.7)*43758.5453;return x-Math.floor(x)}; // the same on both pages
const hex=(a,b)=>Math.floor(random(a,b)*256).toString(16).padStart(2,'0');
const layer=(width,height,scale)=>{
  const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d');
  canvas.width=Math.ceil(width*scale);canvas.height=Math.ceil(height*scale);ctx.scale(scale,scale);
  return {canvas,ctx};
};
const mono=(size,weight=600)=>`${weight} ${size}px ui-monospace,SFMono-Regular,Menlo,Consolas,monospace`;

// Where each line of text on the screen is, so that it can be encrypted in place.
const textLines=()=>{
  const lines=[],range=document.createRange(),walk=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
  while(walk.nextNode()&&lines.length<400){
    const node=walk.currentNode;
    if(!node.data.trim()||!node.parentElement.checkVisibility?.({visibilityProperty:true})||node.parentElement.closest('script,style,.skip'))continue;
    range.selectNodeContents(node);
    for(const {left,top,width,height} of range.getClientRects())
      if(width>4&&height>6&&top<innerHeight&&top+height>0&&left<innerWidth&&left+width>0)lines.push({left,top,width,height});
  }
  return lines;
};

// Each scene draws the moment t, in ms. The old page leaves at `covered` and the
// new page picks up from there, so both must look the same at that moment.
const security={covered:1000,end:2450,make(ctx,width,height,scale,link){
  const step=Math.max(Math.min(width/30,34),20),columns=Math.ceil(width/step),rows=Math.ceil(height/step);
  const field=layer(width,height,scale),size=Math.min(width*.44,height*.3,260);
  const lines=link?textLines():[],from=link?.getBoundingClientRect();
  const startX=from?from.left+from.width/2:0,startY=from?from.top+from.height/2:0,reach=Math.hypot(width,height);
  const delay=(x,y)=>Math.hypot(x-startX,y-startY)/reach;
  field.ctx.textAlign='center';field.ctx.textBaseline='middle';field.ctx.font=mono(step*.46);
  const byte=(c,r,beat)=>{
    field.ctx.fillStyle=NAVY;field.ctx.fillRect(c*step,r*step,step+1,step+1);
    field.ctx.fillStyle=random(c+beat,r)<.12?PALE:TEAL;
    field.ctx.fillText(hex(c+r*61,beat),(c+.5)*step,(r+.5)*step);
  };
  for(let r=0;r<rows;r++)for(let c=0;c<columns;c++)byte(c,r,0);
  const keyhole=()=>{ // around its own centre, for a lock one unit wide
    ctx.beginPath();ctx.arc(0,0,.115,.32*Math.PI,.68*Math.PI,true);
    ctx.lineTo(-.1,.27);ctx.lineTo(.1,.27);ctx.closePath();
  };
  const drawLock=(open,zoom,grow)=>{
    ctx.save();ctx.translate(width/2,height*.5);ctx.scale(size*zoom*grow,size*zoom*grow);
    ctx.save();ctx.translate(0,-.36-.1*open);
    ctx.translate(.3,0);ctx.scale(1-1.9*open,1);ctx.translate(-.3,0); // swings around its right leg
    ctx.beginPath();ctx.moveTo(-.3,.16);ctx.lineTo(-.3,-.1);ctx.arc(0,-.1,.3,Math.PI,0);ctx.lineTo(.3,.3);
    ctx.lineWidth=.12;ctx.strokeStyle=WHITE;ctx.stroke();ctx.restore();
    ctx.fillStyle=SUNSET;ctx.beginPath();ctx.roundRect(-.5,-.3,1,.8,.05);ctx.fill();
    ctx.translate(0,.03);keyhole();ctx.fillStyle=NAVY;ctx.fill();
    if(open>0){ctx.globalCompositeOperation='destination-out';ctx.globalAlpha=clamp(open*1.5);ctx.fill()}
    ctx.restore();
  };
  let last=0;
  return (t,now)=>{
    const beat=Math.floor(now/110);
    if(beat!==last){ // a few bytes keep changing
      last=beat;
      for(let i=0;i<columns*rows/40;i++)byte(Math.floor(random(i,beat)*columns),Math.floor(random(beat,i)*rows),beat%997);
    }
    if(t<800){
      ctx.textAlign='left';ctx.textBaseline='middle';
      for(const [i,l] of lines.entries()){
        const since=t-delay(l.left,l.top)*360;
        if(since<0)continue;
        const shown=l.width*ease(since/160),font=Math.min(l.height*.62,64);
        ctx.fillStyle=TEAL;ctx.fillRect(l.left-2,l.top,shown+4,l.height);
        ctx.save();ctx.beginPath();ctx.rect(l.left,l.top,shown,l.height);ctx.clip();
        ctx.font=mono(font);ctx.fillStyle=WHITE;
        let text='';
        for(let k=0;k<Math.min(l.width/font/1.2+1,90);k++)text+=hex(k+i*97,beat%997);
        ctx.fillText(text,l.left,l.top+l.height*.54);ctx.restore();
      }
      for(let r=0;r<rows;r++)for(let c=0;c<columns;c++){
        const x=c*step,y=r*step,since=t-230-delay(x,y)*340-random(c,r)*130;
        if(since<0)continue;
        ctx.drawImage(field.canvas,x*scale,y*scale,step*scale,step*scale,x,y,step+.5,step+.5);
        if(since<130){ctx.globalAlpha=1-since/130;ctx.fillStyle=PALE;ctx.fillRect(x,y,step+.5,step+.5);ctx.globalAlpha=1}
      }
    }else ctx.drawImage(field.canvas,0,0,width,height);
    if(t<650)return;
    const grow=ease((t-650)/260),open=ease((t-1640)/220),fly=clamp((t-1800)/(this.end-1800));
    const enough=Math.hypot(width,height)/2/(size*.1);
    const letter=Math.min(width/21,30),gap=letter*2;
    ctx.save();ctx.globalAlpha=grow*(1-clamp(fly*5));ctx.textAlign='center';ctx.textBaseline='middle';ctx.font=mono(letter,700);
    const y=height*.5+size*.5+letter*2.4;
    ctx.fillStyle=NAVY;ctx.fillRect(width/2-gap*4.3,y-letter*1.1,gap*8.6,letter*2.2);
    for(let i=0;i<8;i++){
      const found=t>=1060+i*70;
      ctx.fillStyle=found?SUNSET:PALE;
      ctx.fillText(found?hex(i,5):hex(i,Math.floor(now/60)%997),width/2+(i-3.5)*gap,y);
      ctx.fillRect(width/2+(i-3.5)*gap-letter*.65,y+letter*.75,letter*1.3,2);
    }
    ctx.restore();
    drawLock(open,enough**(fly**1.6),grow);
  };
}};

const motorsport={covered:1080,end:2300,make(ctx,width,height,scale){
  // Everything on the track is drawn as if the cars drive right; a tall screen turns it to drive up.
  const tall=height>width,long=tall?height:width,wide=tall?width:height;
  const lanes=Math.max(Math.round(wide/(tall?135:165)),3),lane=wide/lanes,out=1330;
  const unit=Math.min(lane*.58/2,long*.23/5.6),carLength=unit*5.6; // px per metre
  const slot=i=>long*(tall?.34:.4)-(i%2?carLength*.62:0); // where each nose stops
  const line=long*(tall?.4:.45),square=lane/8;
  const track=layer(long,wide,scale);
  {
    const c=track.ctx;
    c.fillStyle='#30383c';c.fillRect(0,0,long,wide);
    for(let i=0;i<long*wide/260;i++){c.fillStyle=random(i,1)<.5?'#3b4448':'#272e32';c.fillRect(random(i,2)*long,random(i,3)*wide,2,2)}
    for(let i=0;i<lanes;i++){
      const middle=(i+.5)*lane,nose=slot(i)+unit*.35,half=unit*1.35;
      c.fillStyle='#20262a';
      for(const side of [-1,1])c.fillRect(0,middle+side*unit*.78-unit*.19,long,unit*.38); // rubber laid by earlier cars
      c.strokeStyle=WHITE;c.lineWidth=Math.max(unit*.13,3);
      c.beginPath();c.moveTo(nose-unit*1.6,middle-half);c.lineTo(nose,middle-half);c.lineTo(nose,middle+half);c.lineTo(nose-unit*1.6,middle+half);c.stroke();
    }
    for(let r=0;r*square<wide;r++)for(let k=0;k<3;k++){c.fillStyle=(r+k)%2?NAVY:WHITE;c.fillRect(line+k*square,r*square,square+.5,square+.5)}
  }
  const puff=layer(64,64,1),soft=puff.ctx.createRadialGradient(32,32,0,32,32,32);
  soft.addColorStop(0,'rgba(215,223,227,.8)');soft.addColorStop(1,'rgba(215,223,227,0)');
  puff.ctx.fillStyle=soft;puff.ctx.fillRect(0,0,64,64);
  const shape=(colour,points)=>{ // the same outline on both sides of the car
    ctx.fillStyle=colour;ctx.beginPath();
    for(const [x,y] of points)ctx.lineTo(x,y);
    for(const [x,y] of [...points].reverse())ctx.lineTo(x,-y);
    ctx.closePath();ctx.fill();
  };
  const paints=[[SUNSET,NAVY],[WHITE,TEAL],[PALE,NAVY],[TEAL,SUNSET],[SAND,TEAL]];
  const drawCar=(nose,middle,i)=>{
    const [paint,trim]=paints[i%paints.length];
    ctx.save();ctx.translate(nose-unit*2.8,middle);ctx.scale(unit,unit);
    ctx.fillStyle='#101517';
    for(const side of [-1,1]){
      ctx.beginPath();ctx.roundRect(1.25,side*.79-.17,.72,.34,.08);ctx.roundRect(-2.15,side*.77-.21,.74,.42,.08);ctx.fill();
      ctx.fillRect(1.56,Math.min(side*.7,0),.07,.7);ctx.fillRect(-1.8,Math.min(side*.7,0),.09,.7);
    }
    shape('#101517',[[-1.75,.3],[-1.3,.68],[.75,.7],[1.05,.3]]); // floor
    shape(paint,[[-2.3,.09],[-1.4,.26],[-.7,.55],[.35,.6],[.6,.34],[1.3,.2],[2.6,.09]]);
    shape(trim,[[-2.2,.05],[-.35,.17],[-.35,0]]);
    shape(trim,[[2.35,.97],[2.55,.97],[2.8,.2],[2.8,0],[2.5,0],[2.45,.2]]);
    shape(paint,[[2.28,1],[2.72,1],[2.72,.93],[2.28,.93]]);
    shape(trim,[[-2.75,.72],[-2.35,.72]]);shape(paint,[[-2.8,.76],[-2.3,.76],[-2.3,.68],[-2.8,.68]]);
    ctx.fillStyle='#101517';ctx.beginPath();ctx.ellipse(.3,0,.46,.23,0,0,7);ctx.fill(); // cockpit
    ctx.fillStyle=paint===SUNSET?WHITE:SUNSET;ctx.beginPath();ctx.arc(.15,0,.15,0,7);ctx.fill(); // helmet
    ctx.strokeStyle='#101517';ctx.lineWidth=.07;ctx.beginPath();ctx.arc(.2,0,.27,-1.9,1.9);ctx.moveTo(.47,0);ctx.lineTo(.85,0);ctx.stroke(); // halo
    ctx.restore();
  };
  const drawLights=t=>{
    const size=Math.min(tall?width*.15:width*.075,height*.15),gap=size*1.14,centre=tall?width/2:width*.72;
    const middle=tall?height*.27:height/2,hidden=middle+size*2.2;
    const top=middle-size-hidden*(1-ease((t-260)/240))-hidden*clamp((t-out-130)/260)**2;
    if(top<-size*2.3)return;
    ctx.fillStyle='#101517';ctx.fillRect(centre-gap*2.6,top-hidden,size*.16,hidden+4);ctx.fillRect(centre+gap*2.6-size*.16,top-hidden,size*.16,hidden+4);
    ctx.fillRect(centre-gap*2.6,top-size*.12,gap*5.2,size*.14);
    for(let i=0;i<5;i++){
      const x=centre+(i-2)*gap,on=t>=520+i*110&&t<out;
      ctx.fillStyle='#101517';ctx.beginPath();ctx.roundRect(x-size/2,top,size,size*2,4);ctx.fill();
      for(const y of [top+size*.54,top+size*1.46]){
        if(on){
          const glow=ctx.createRadialGradient(x,y,size*.3,x,y,size*.75);
          glow.addColorStop(0,'rgba(255,40,25,.55)');glow.addColorStop(1,'rgba(255,40,25,0)');
          ctx.fillStyle=glow;ctx.fillRect(x-size*.75,y-size*.75,size*1.5,size*1.5);
        }
        ctx.fillStyle=on?'#ff2819':'#2c3336';ctx.beginPath();ctx.arc(x,y,size*.36,0,7);ctx.fill();
      }
    }
  };
  return (t,now)=>{
    ctx.save();
    if(tall){ctx.translate(0,height);ctx.rotate(-Math.PI/2)}
    const cars=[];
    for(let i=0;i<lanes;i++){
      const y=i*lane,middle=y+lane/2,go=t-out-30-random(i,4)*110;
      const seconds=Math.max(go,0)/1000,gone=long*(1.15*seconds+2.1*seconds**2)*(.92+random(i,6)*.16);
      let nose=slot(i)-long*.75*(1-ease((t-180-random(i,5)*120)/420));
      if(go<=0&&t>600)nose+=Math.sin(now/17+i*2)*unit*.015; // engines running
      if(go>0)nose+=gone;
      const left=long*(1-ease((t-i*35)/300)),back=go>0?nose-carLength*.9:0,start=Math.max(left,back);
      if(start<long)ctx.drawImage(track.canvas,start*scale,y*scale,(long-start)*scale,lane*scale,start,y,long-start+1,lane+.5);
      if(go>0)for(let k=0;k<9;k++){ // the track tears away in strips behind the car
        const strip=lane/9,length=Math.min(gone*.5,long*.3)*random(i*9+k,7),tail=Math.max(back-length,0);
        if(tail<long&&back>0)ctx.drawImage(track.canvas,tail*scale,(y+k*strip)*scale,Math.max(Math.min(back,long)-tail,1)*scale,strip*scale,tail,y+k*strip,Math.min(back,long)-tail+1,strip+.5);
      }
      cars.push([nose,middle,i,go]);
    }
    for(const [nose,middle,i,go] of cars){
      if(go>0)for(let k=0;k<14;k++){ // tyre smoke
        const age=go-k*16;
        if(age<0||age>420)continue;
        const x=slot(i)-carLength*.85+k*unit*.35-age*.05,side=k%2?1:-1;
        const size=unit*(.5+age/200);
        ctx.globalAlpha=.6*(1-age/420);ctx.drawImage(puff.canvas,x-size,middle+side*unit*(.77+age/900)-size,size*2,size*2);ctx.globalAlpha=1;
      }
      if(nose-carLength<long)drawCar(nose,middle,i);
    }
    ctx.restore();
    drawLights(t);
  };
}};
const scenes={security,motorsport};

const play=(to,arriving,done,{hold,link}={})=>{
  const width=innerWidth,height=innerHeight,scale=Math.min(devicePixelRatio,2),scene=scenes[to];
  const {canvas,ctx}=layer(width,height,scale),draw=scene.make(ctx,width,height,scale,link);
  canvas.className='switch-cover';canvas.setAttribute('aria-hidden','true');
  document.documentElement.append(canvas);
  const from=arriving?scene.covered:0,until=arriving?scene.end:scene.covered;
  let start=0,ready=!hold,finished=false;
  const show=(t,now)=>{ctx.clearRect(0,0,width,height);draw(t,now)};
  show(from,performance.now());
  hold?.then(()=>{ready=true});
  const tick=now=>{
    if(!canvas.isConnected)return;
    if(!start&&ready)start=now;
    const t=Math.min(from+(start?now-start:0),until);
    show(t,now);
    if(t===until&&!finished){finished=true;done(canvas)}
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
  play(link.dataset.to,false,()=>{location.href=link.href},{link});
});
addEventListener('pageshow',e=>{ // the Back button can bring back a page that was left covered
  if(!e.persisted)return;
  leaving=false;
  document.querySelectorAll('.switch-cover').forEach(c=>c.remove());
});

let arriving=null;
try{arriving=JSON.parse(sessionStorage.getItem(KEY));sessionStorage.removeItem(KEY)}catch{}
if(arriving&&scenes[arriving.to]&&arriving.href===location.href&&Date.now()-arriving.at<15000&&!still.matches){
  addEventListener('pagereveal',skipFade,{once:true});
  document.documentElement.classList.add('switching');
  const loaded=new Promise(resolve=>document.addEventListener('DOMContentLoaded',resolve,{once:true}));
  play(arriving.to,true,canvas=>{
    canvas.remove();document.documentElement.classList.remove('switching');
  },{hold:loaded});
}
}
