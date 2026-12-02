// Автоматско ажурирање: проверува дали страницата има нова верзија на GitHub.
(()=>{const V=(document.querySelector('meta[name=appv]')||{}).content||'';
if('serviceWorker' in navigator){navigator.serviceWorker.register('sw.js',{updateViaCache:'none'}).then(r=>{r.update();document.addEventListener('visibilitychange',()=>{if(!document.hidden)r.update()})}).catch(()=>{})}
const chk=()=>fetch(location.pathname+'?t='+Date.now(),{cache:'no-store'}).then(r=>r.ok?r.text():'').then(t=>{const m=t.match(/name="appv" content="([^"]+)"/);if(!m||m[1]===V)return;let k='';try{k=sessionStorage.getItem('appv-rl')}catch(e){}if(k===m[1])return;try{sessionStorage.setItem('appv-rl',m[1])}catch(e){}location.reload()}).catch(()=>{});
document.addEventListener('visibilitychange',()=>{if(!document.hidden)chk()});chk();})();

// Децимални броеви: сите полиња за броеви примаат и запирка и точка (iPhone покажува тастатура со запирка).
(()=>{if(window.__dec)return;window.__dec=1;
const fix=el=>{if(el.type==='number'){el.type='text';el.inputMode='decimal';el.autocomplete='off';el.setAttribute('autocorrect','off');el.spellcheck=false}};
const scan=r=>{if(!r||r.nodeType!==1)return;if(r.matches('input[type=number]'))fix(r);r.querySelectorAll('input[type=number]').forEach(fix)};
document.addEventListener('input',e=>{const t=e.target;if(t&&t.tagName==='INPUT'&&t.inputMode==='decimal'&&t.value.indexOf(',')>=0){const p=t.selectionStart;t.value=t.value.replace(/,/g,'.');try{t.setSelectionRange(p,p)}catch(x){}}},true);
const go=()=>{scan(document.documentElement);new MutationObserver(ms=>ms.forEach(m=>m.addedNodes.forEach(scan))).observe(document.documentElement,{childList:true,subtree:true})};
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',go);else go();})();
