// Going from one homepage straight to the other, the new side slides across like a slab. This runs before the page is
// first drawn, because the browser asks then how to change pages. site.css has the movement.
const HERE=document.currentScript.src;
addEventListener('pagereveal',e=>{
  const from=e.viewTransition&&self.navigation?.activation?.from?.url,root=new URL('../',HERE).pathname;
  if(!from)return;
  const was=new URL(from).pathname.replace(/index\.html$/,''),is=location.pathname.replace(/index\.html$/,'');
  if(was===root&&is===root+'security/')e.viewTransition.types.add('to-cyber');
  if(is===root&&was===root+'security/')e.viewTransition.types.add('to-motorsport');
});
