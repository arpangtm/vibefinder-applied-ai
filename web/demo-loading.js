/* Presentation-only delay: ranking and data remain entirely local. */
(function(root){
 const delayMs=2400;
 function create(){
  let timer=null,target=null;
  function cancel(){
   if(timer!==null)clearTimeout(timer);timer=null;
   if(target){target.removeAttribute('aria-busy');target.classList.remove('demo-is-loading');const loader=target.querySelector('.demo-loading');if(loader)loader.remove();}target=null;
  }
  function start(container,ready){
   cancel();target=container;container.setAttribute('aria-busy','true');container.classList.add('demo-is-loading');
   const loader=document.createElement(container.tagName==='UL'?'li':'div');loader.className='demo-loading';loader.setAttribute('role','status');loader.setAttribute('aria-live','polite');
   const wave=document.createElement('div');wave.className='demo-loading-wave';wave.setAttribute('aria-hidden','true');for(let i=0;i<5;i++)wave.append(document.createElement('span'));
   const title=document.createElement('strong');title.textContent='Preparing your mix';
   loader.append(wave,title);
   const rows=document.createElement('div');rows.className='demo-skeletons';rows.setAttribute('aria-hidden','true');for(let i=0;i<4;i++){const row=document.createElement('div');row.className='demo-skeleton-row';for(let j=0;j<3;j++)row.append(document.createElement('span'));rows.append(row);}loader.append(rows);container.replaceChildren(loader);
   timer=setTimeout(()=>{cancel();ready();},delayMs);
  }
  return {start,cancel};
 }
 root.DemoLoading={create,delayMs};
})(typeof globalThis!=='undefined'?globalThis:this);
