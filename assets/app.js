const nav = document.querySelector('.navtoggle');
nav?.addEventListener('click', () => {
  nav.setAttribute('aria-expanded',document.querySelector('#nav').classList.toggle('open'));
});
document.addEventListener('keydown', e => {
  if(e.key==='Escape'){
    const profile=document.querySelector('.profile[open]');
    if(profile){ profile.open=false; profile.querySelector('summary').focus(); }
    if(nav?.getAttribute('aria-expanded')==='true'){nav.click();nav.focus();}
  }
});
document.addEventListener('click', e=>{
  const profile=document.querySelector('.profile[open]');
  if(profile && !profile.contains(e.target))profile.open=false;
});
const filter=document.querySelector('form.filter');
if(filter){
  filter.querySelectorAll('select').forEach(el=>el.addEventListener('change',()=>filter.requestSubmit()));
  const search=filter.querySelector('input');
  let timer;
  search.addEventListener('input',()=>{
    clearTimeout(timer);
    timer=setTimeout(()=>{sessionStorage.setItem('focusSearch','yes');filter.requestSubmit();},550);
  });
  if(sessionStorage.getItem('focusSearch')){
    sessionStorage.removeItem('focusSearch');
    search.focus();search.setSelectionRange(search.value.length,search.value.length);
  }
}
const draft=document.querySelector('#draft');
draft?.addEventListener('submit',async e=>{
  e.preventDefault();
  const result=document.querySelector('#result');
  const data=new FormData(draft);
  const action=e.submitter.value;
  data.set('action',action);
  const buttons=draft.querySelectorAll('button');
  buttons.forEach(b=>b.disabled=true);
  result.hidden=false;result.className='notice';result.textContent='Verificăm soldul…';
  let stale=false;
  try {
    const response=await fetch(draft.getAttribute('action'),{method:'POST',body:data});
    const json=await response.json();
    if(!response.ok){
      stale=true;
      result.classList.add('error');
      result.textContent=json.error;
      document.querySelector('#regen').hidden=false;
      return;
    }
    if(action==='contact'){window.location.assign('/azi');return;}
    const field=document.querySelector('#body');
    try {await navigator.clipboard.writeText(field.value);}
    catch {
      field.select();
      if(!document.execCommand('copy'))throw new Error();
    }
    result.textContent='Mesaj copiat. Confirmă contactul doar după ce ai discutat cu clientul.';
  } catch {
    result.classList.add('error');
    result.textContent='Operațiunea nu a reușit. Verifică sesiunea, conexiunea și permisiunea de copiere.';
  } finally {if(!stale)buttons.forEach(b=>b.disabled=false);}
});
