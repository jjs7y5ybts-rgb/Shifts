// Автоматско ажурирање: проверува дали страницата има нова верзија на GitHub.
(()=>{const V=(document.querySelector('meta[name=appv]')||{}).content||'';
if('serviceWorker' in navigator){navigator.serviceWorker.register('sw.js',{updateViaCache:'none'}).then(r=>{r.update();document.addEventListener('visibilitychange',()=>{if(!document.hidden)r.update()})}).catch(()=>{})}
const chk=()=>fetch(location.pathname+'?t='+Date.now(),{cache:'no-store'}).then(r=>r.ok?r.text():'').then(t=>{const m=t.match(/name="appv" content="([^"]+)"/);if(!m||m[1]===V)return;let k='';try{k=sessionStorage.getItem('appv-rl')}catch(e){}if(k===m[1])return;try{sessionStorage.setItem('appv-rl',m[1])}catch(e){}location.reload()}).catch(()=>{});
document.addEventListener('visibilitychange',()=>{if(!document.hidden)chk()});chk();})();
