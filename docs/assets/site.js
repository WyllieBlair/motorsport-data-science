{
const filters=document.querySelector('.filters');
if(filters){
  filters.hidden=false;
  const buttons=[...filters.querySelectorAll('button')],cards=[...document.querySelectorAll('.card')];
  filters.addEventListener('click',e=>{
    const chosen=e.target.closest('button');
    if(!chosen)return;
    buttons.forEach(b=>b.setAttribute('aria-pressed',b===chosen));
    cards.forEach(c=>{c.hidden=chosen.dataset.filter!==''&&c.dataset.skill!==chosen.dataset.filter});
  });
}
const menu=document.querySelector('.menu');
if(menu){
  document.addEventListener('click',e=>{if(!menu.contains(e.target))menu.open=false});
  document.addEventListener('keydown',e=>{
    if(e.key==='Escape'&&menu.open){menu.open=false;menu.querySelector('summary').focus()}
  });
}
}
