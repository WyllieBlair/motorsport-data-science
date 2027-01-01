{
const $=id=>document.getElementById(id);
const make=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e};
const title=t=>t[0]+t.slice(1).toLowerCase();
let data;
const NAMES={ALB:'Alexander Albon',ALO:'Fernando Alonso',ANT:'Kimi Antonelli',BEA:'Oliver Bearman',BOR:'Gabriel Bortoleto',BOT:'Valtteri Bottas',CAM:'Rafael Camara',COL:'Franco Colapinto',DOO:'Jack Doohan',GAS:'Pierre Gasly',HAD:'Isack Hadjar',HAM:'Lewis Hamilton',HIR:'Ryo Hirakawa',HUL:'Nico Hulkenberg',LAW:'Liam Lawson',LEC:'Charles Leclerc',LIN:'Arvid Lindblad',NOR:'Lando Norris',OCO:'Esteban Ocon',PER:'Sergio Perez',PIA:'Oscar Piastri',RUS:'George Russell',SAI:'Carlos Sainz',STR:'Lance Stroll',TSU:'Yuki Tsunoda',VER:'Max Verstappen'};
const full=d=>NAMES[d.name]||d.name;
const option=(value,text)=>{const o=make('option','',text);o.value=value;return o};
const race=()=>data.races[$('race').value];

function setDrivers(){
  $('driver').replaceChildren(...race().drivers.map((d,i)=>option(i,`${i+1}. ${full(d)}`)));
}
function draw(){
  const r=race(),d=r.drivers[$('driver').value],real=r.result[d.name];
  const rows=r.plans.map((p,i)=>{
    const c=d.counts[i],share=n=>c.slice(0,n).reduce((a,b)=>a+b,0)/data.runs;
    return {p,c,mean:c.reduce((a,b,k)=>a+b*(k+1),0)/data.runs,podium:share(3),points:share(10)};
  }).sort((a,b)=>a.mean-b.mean);
  const top=Math.max(...rows.flatMap(x=>x.c)),stops=rows[0].p.stops.length;
  const close=rows.filter(x=>x.mean-rows[0].mean<0.3).length;
  $('summary').textContent=close>1?`${close} plans are too close to call for ${full(d)}`
    :`Best plan for ${full(d)}: ${stops} stop${stops>1?'s':''}, finishing ${rows[0].mean.toFixed(1)} on average`;
  $('actual').textContent=real?`In the real race, ${full(d)} was number ${real} of the cars that finished. That place is marked in orange.`
    :`${full(d)} did not finish the real race.`;
  const shown=rows.map(x=>{
    const row=make('div','plan'),left=make('div'),mid=make('div'),stats=make('div','stats');
    left.append(make('div','name',`${x.p.tyres.map(title).join(', ')}: stop on lap${x.p.stops.length>1?'s':''} ${x.p.stops.join(', ').replace(/, (\d+)$/,' and $1')}`));
    const strip=make('div','stints'),edges=[0,...x.p.stops,r.laps];
    x.p.tyres.forEach((t,k)=>{const s=make('span',`stint ${t}`,title(t));s.style.flex=edges[k+1]-edges[k];strip.append(s)});
    left.append(strip);
    const bars=make('div','bars'),ticks=make('div','ticks');
    bars.setAttribute('role','img');
    bars.setAttribute('aria-label',`Finishing positions: average ${x.mean.toFixed(1)}, podium ${Math.round(x.podium*100)}%, top ten ${Math.round(x.points*100)}%`);
    x.c.forEach((n,k)=>{
      const cell=make('div',k+1===real?'real':''),bar=make('i');bar.style.height=`${100*n/top}%`;cell.append(bar);
      cell.onpointermove=e=>{const t=$('tip');t.hidden=false;t.textContent=`Finishes ${k+1}: ${(100*n/data.runs).toFixed(1)}%`;
        t.style.left=`${Math.min(Math.max(e.clientX,80),innerWidth-80)}px`;t.style.top=`${e.clientY}px`};
      cell.onpointerleave=()=>{$('tip').hidden=true};
      bars.append(cell);
      const tick=make('span');
      if(k+1===real)tick.append(make('b','',k+1));
      else if([1,5,10,15,20].includes(k+1)&&Math.abs(k+1-(real||99))>1)tick.textContent=k+1;
      ticks.append(tick);
    });
    const mean=make('b','mean');mean.style.left=`${100*(x.mean-.5)/x.c.length}%`;bars.append(mean);
    mid.append(bars,ticks,make('div','axis','Finishing place'));
    stats.append(make('b','main',x.mean.toFixed(1)),make('span','','average'),make('b','',`${Math.round(x.podium*100)}%`),make('span','','podium'),make('b','',`${Math.round(x.points*100)}%`),make('span','','top ten'));
    row.append(left,mid,stats);return row;
  });
  // The best three are the choice worth reading. The rest wait behind one line.
  const rest=shown.slice(3),open=$('plans').querySelector('details')?.open;
  $('plans').replaceChildren(...shown.slice(0,3));
  if(rest.length){
    const more=make('details','others');more.open=!!open;
    more.append(make('summary','',rest.length>1?`Show the ${rest.length} slower plans`:'Show the slower plan'),...rest);
    $('plans').append(more);
  }
}
$('pick').addEventListener('submit',e=>e.preventDefault());
fetch('data.json').then(r=>{if(!r.ok)throw Error(r.status);return r.json()}).then(j=>{
  data=j;
  $('race').replaceChildren(...data.races.map((r,i)=>option(i,r.race)));
  $('race').value=data.races.findIndex(r=>r.race.includes('Catalunya'));
  $('race').onchange=()=>{setDrivers();draw()};
  $('driver').onchange=draw;
  setDrivers();draw();
}).catch(()=>{$('plans').replaceChildren();$('summary').textContent='The results could not be loaded. Try refreshing the page.'});
}
