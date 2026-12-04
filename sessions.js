/* Сесии (Азија, Лондон, Њујорк) во локално време — се црта во елемент со id="sessions" */
(function(){
const S=[
 {ic:'🌏',n:'Азија',a:20*60,b:24*60,s:'Asian range — liquidity за утре'},
 {ic:'🇬🇧',n:'Лондон',a:2*60,b:5*60,s:'London open killzone'},
 {ic:'🇺🇸',n:'Њујорк AM',a:9*60+30,b:11*60,s:'Главен прозорец (9:30 отворање)',main:1},
 {ic:'🇺🇸',n:'Њујорк PM',a:13*60+30,b:16*60,s:'Попладневна сесија'},
 {ic:'⏸️',n:'CME пауза',a:17*60,b:18*60,s:'Фјучерсите не тргуваат',off:1}
];
const off=(tz,d)=>{const p={};new Intl.DateTimeFormat('en-US',{timeZone:tz,hourCycle:'h23',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'}).formatToParts(d).forEach(x=>p[x.type]=x.value);return Math.round((Date.UTC(+p.year,p.month-1,+p.day,+p.hour%24,+p.minute,+p.second)-d.getTime())/60000)};
const hm=m=>{m=((m%1440)+1440)%1440;return Math.floor(m/60)+':'+String(m%60).padStart(2,'0')};
const dur=m=>m>=60?Math.floor(m/60)+'ч '+(m%60?m%60+'м':''):m+'м';
const css=document.createElement('style');css.textContent='.ss{background:var(--card);border-radius:16px;padding:12px 14px;margin-top:10px;border:1px solid var(--line)}.ss h3{margin:0 0 4px;font-size:15px;display:flex;justify-content:space-between;gap:8px}.ss h3 small{color:var(--mut);font-weight:400}.ssr{display:grid;grid-template-columns:26px 1fr auto;gap:8px;align-items:center;padding:7px 0;border-top:1px solid var(--line);font-size:14.5px}.ssr:first-of-type{border-top:0}.ssr b{font-variant-numeric:tabular-nums}.ssr small{display:block;color:var(--mut);font-size:12px}.ssr .st{font-size:12px;font-weight:700;border-radius:9px;padding:3px 8px;white-space:nowrap}.ss .on{background:var(--okb);color:var(--ok)}.ss .nx{background:var(--bg);color:var(--mut)}.ss .pz{background:var(--nob);color:var(--no)}.ssr.act{background:color-mix(in srgb,var(--ok) 8%,transparent);border-radius:10px;margin:0 -6px;padding:7px 6px}.ss .cl{background:var(--warnb);color:var(--warn);border-radius:10px;padding:8px 10px;font-size:13.5px;margin-bottom:6px}';document.head.appendChild(css);
function draw(){const el=document.getElementById('sessions');if(!el)return;const now=new Date(),o=off('America/New_York',now),diff=-now.getTimezoneOffset()-o,ny=new Date(now.getTime()+o*60000),wd=ny.getUTCDay(),m=ny.getUTCHours()*60+ny.getUTCMinutes();
  const closed=(wd===5&&m>=17*60)||wd===6||(wd===0&&m<18*60);
  let h='<div class="ss"><h3>🕐 Сесии <small>кај тебе · NY сега '+hm(m)+'</small></h3>';
  if(closed)h+='<div class="cl">Фјучерсите се затворени за викенд. Отвораат во недела 18:00 NY ('+hm(18*60+diff)+' кај тебе).</div>';
  h+=S.map(x=>{const act=!closed&&(x.b>x.a?m>=x.a&&m<x.b:(m>=x.a||m<x.b%1440));let to=(x.a-m+1440)%1440;
    const st=act?(x.off?'<span class="st pz">пауза · '+dur((x.b-m+1440)%1440)+'</span>':'<span class="st on">ВО ТЕК · уште '+dur((x.b-m+1440)%1440)+'</span>'):'<span class="st nx">за '+dur(to)+'</span>';
    return'<div class="ssr'+(act&&!x.off?' act':'')+'"><span>'+x.ic+'</span><span><b>'+x.n+' '+hm(x.a+diff)+'–'+hm(x.b+diff)+'</b>'+(x.main?' ★':'')+'<small>'+x.s+' · NY '+hm(x.a)+'–'+hm(x.b)+'</small></span>'+st+'</div>'}).join('');
  el.innerHTML=h+'</div>'}
window.drawSessions=draw;draw();setInterval(draw,30000);document.addEventListener('visibilitychange',()=>{if(!document.hidden)draw()});
})();
