{
// Search the projects, or show only the ones with something to try.
const find=document.getElementById('find');
if(find){
  const rows=[...document.querySelectorAll('.board li')],only=document.getElementById('only-tools'),none=document.querySelector('.none');
  const shown=document.getElementById('shown');
  const show=()=>{
    const words=find.value.toLowerCase().split(/\s+/).map(w=>w.replace(/s$/,'')).filter(Boolean); // tyres finds tyre
    for(const row of rows){
      const text=`${row.dataset.about} ${row.textContent} ${row.closest('.board').querySelector('header')?.textContent??''}`.toLowerCase();
      row.hidden=only.checked&&!row.querySelector('.try')||!words.every(w=>text.includes(w));
    }
    for(const board of document.querySelectorAll('.board'))board.hidden=!board.querySelector('li:not([hidden])');
    const left=rows.filter(row=>!row.hidden).length;
    none.hidden=left>0;shown.textContent=left===rows.length?`${left} projects`:`${left} of ${rows.length} projects`;
  };
  find.closest('.finder').hidden=false;
  find.addEventListener('input',show);only.addEventListener('change',show);
  document.getElementById('clear-find').addEventListener('click',()=>{find.value='';only.checked=false;show();find.focus()});
  show(); // the browser may bring back an earlier search
}

// The two laps at the top of the homepage: pointing at them reads both at that place.
const plots=document.getElementById('plots');
if(plots){
  const lap=JSON.parse(document.getElementById('plot-data').textContent),far=lap.km.at(-1),get=id=>document.getElementById(id);
  const needle=document.createElement('div');needle.className='needle';plots.append(needle);
  const go=km=>{
    const i=lap.km.reduce((best,v,k)=>Math.abs(v-km)<Math.abs(lap.km[best]-km)?k:best,0),d=lap.delta[i];
    needle.style.left=`${100*lap.km[i]/far}%`;
    const second=document.createElement('span');second.className='second';second.textContent=lap.slow[i];
    get('plot-speed').replaceChildren(String(lap.fast[i]),second);
    get('plot-delta').textContent=`${d<0?'−':'+'}${Math.abs(d).toFixed(3)}`;
    get('plot-delta').className=d>0?'time-lost':d<0?'time-gained':'';
    get('plot-at').textContent=`${lap.km[i].toFixed(2)} km`;
  };
  const point=e=>{const box=plots.getBoundingClientRect();go((e.clientX-box.left)/box.width*far)};
  plots.addEventListener('pointermove',point);plots.addEventListener('pointerdown',point);
  go(+plots.dataset.start);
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
