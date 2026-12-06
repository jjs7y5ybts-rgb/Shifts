// Заеднички податоци и пресметки за сите модули (смени, празници, часови).
const DN=['недела','понеделник','вторник','среда','четврток','петок','сабота'];
const MN=['јануари','февруари','март','април','мај','јуни','јули','август','септември','октомври','ноември','декември'];
const WD=['пон','вто','сре','чет','пет','саб','нед'];
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pad=n=>String(n).padStart(2,'0');
const keyOf=d=>d.getFullYear()+'-'+pad(d.getMonth()+1)+'-'+pad(d.getDate());
const idx=k=>{const[y,m,d]=k.split('-').map(Number);return Math.round(Date.UTC(y,m-1,d)/864e5)};
const fromIdx=i=>{const d=new Date(i*864e5);return d.getUTCFullYear()+'-'+pad(d.getUTCMonth()+1)+'-'+pad(d.getUTCDate())};
const wday=i=>((i%7)+11)%7; // 0 = недела
const todayK=()=>keyOf(new Date());
const $=id=>document.getElementById(id);
const fmtk=v=>String(v).replace('.',',');
const num=v=>{const x=parseFloat(String(v).replace(',','.'));return isFinite(x)?x:0};
const TY={D:{n:'Дневна',s:'Ден',c:'#f5b301',dk:1},N:{n:'Ноќна',s:'Ноќ',c:'#4b4ee0'},R:{n:'Дома',s:'дома',c:'#8b949e',off:1},G:{n:'Слободен ден',s:'слоб.',c:'#119c94',off:1},B:{n:'Боледување',s:'бол.',c:'#c2417a',off:1}};
const DEF=()=>({t:{D:['07:00','19:00'],N:['19:00','07:00']},rest:3,restV:2,anc:{i:idx(todayK()),ph:'D'},per:[],ov:{},ex:{},orth:false,cus:[],baj:{},vac:{ps:1,y:{}},pay:{b:'',y:'',mt:0.5,mx:20,la:10932,fs:53.81,fm:{},k:{wD:1,wN:1.35,sD:1.5,sN:1.85,hD:2.5,hN:2.85,xD:3,xN:3.35,oD:1,eD:1}}});
let S;try{S=JSON.parse(localStorage.getItem('smeni-v2'))}catch(e){}
S=Object.assign(DEF(),S&&S.t?S:{});S.pay=Object.assign(DEF().pay,S.pay);S.ex=S.ex||{};S.baj=S.baj||{};S.pay.k=Object.assign(DEF().pay.k,S.pay.k);
const save=()=>{try{localStorage.setItem('smeni-v2',JSON.stringify(S))}catch(e){}};

/* ---- периоди и циклус ---- */
const inPer=i=>S.per.find(p=>p.f&&p.t&&idx(p.f)<=i&&i<=idx(p.t));
const restLen=i=>inPer(i)?S.restV:S.rest;
let C,fw,bw;
function reset(){C=new Map();HC={};const A=S.anc.i,ph=S.anc.ph;let s;
  if(ph==='D')s={t:'D'};else if(ph==='N')s={t:'N'};else{const j=+ph.slice(1);s={t:'R',r:j,L:Math.max(j,restLen(A-j+1))}}
  C.set(A,s);fw={i:A,s};bw={i:A,s}}
const nxt=(s,i)=>s.t==='D'?{t:'N'}:s.t==='N'?{t:'R',r:1,L:restLen(i)}:s.r<s.L?{t:'R',r:s.r+1,L:s.L}:{t:'D'};
function prv(s,i){if(s.t==='N')return{t:'D'};if(s.t==='R')return s.r>1?{t:'R',r:s.r-1,L:s.L}:{t:'N'};
  for(const L of [...new Set([S.rest,S.restV])].sort((a,b)=>b-a))if(restLen(i-L+1)===L)return{t:'R',r:L,L};
  const L=restLen(i);return{t:'R',r:L,L}}
function base(i){if(C.has(i))return C.get(i);
  while(fw.i<i){fw={i:fw.i+1,s:nxt(fw.s,fw.i+1)};C.set(fw.i,fw.s)}
  while(bw.i>i){bw={i:bw.i-1,s:prv(bw.s,bw.i-1)};C.set(bw.i,bw.s)}
  return C.get(i)}
const code=i=>S.ov[fromIdx(i)]||base(i).t;

/* ---- празници ---- */
let HC={};
function easter(y){const a=y%4,b=y%7,c=y%19,d=(19*c+15)%30,e=(2*a+4*b-d+34)%7,m=Math.floor((d+e+114)/31),day=(d+e+114)%31+1;return idx(y+'-'+pad(m)+'-'+pad(day))+13}
const BAJ={2025:'03-30',2026:'03-20',2027:'03-09'};
// Рачно внесен датум за Рамазан Бајрам има предност пред вградениот.
const bajD=y=>S.baj[y]||BAJ[y]||'';
function hols(y){if(HC[y])return HC[y];const H={},add=(i,n,k)=>{const q=fromIdx(i);if(!H[q])H[q]={n,k}},E=easter(y);
  const L=[['01-01','Нова година'],['01-07','Божиќ'],['05-01','Ден на трудот'],['05-24','Св. Кирил и Методиј'],['08-02','Илинден'],['09-08','Ден на независноста'],['10-11','Ден на востанието'],['10-23','Ден на македонската револуционерна борба'],['12-08','Св. Климент Охридски']].map(([d,n])=>[idx(y+'-'+d),n]);
  L.push([E+1,'Велигден (втор ден)']);const bj=bajD(y);if(bj)L.push([idx(y+'-'+bj),'Рамазан Бајрам']);
  for(const[i,n]of L)add(i,n,'n');
  for(const[i,n]of L)if(wday(i)===0)add(i+1,n+' (пренесен)','n');
  if(S.orth){add(idx(y+'-01-06'),'Бадник','o');add(idx(y+'-01-19'),'Богојавление','o');add(E-2,'Велики петок','o');add(E+47,'Духовден','o');add(idx(y+'-08-28'),'Успение на Богородица','o')}
  for(const c of S.cus)if(c.d&&c.d.slice(0,4)==y)add(idx(c.d),c.n||'Неработен ден','c');
  return HC[y]=H}
const hol=k=>hols(+k.slice(0,4))[k];

/* ---- летно / зимско време (Европа: последна недела во март и октомври) ---- */
const lastSun=(y,m)=>{const e=idx(y+'-'+pad(m)+'-'+new Date(y,m,0).getDate());return e-wday(e)};
const DSTC={};
const dst=y=>DSTC[y]||(DSTC[y]={sp:lastSun(y,3),fa:lastSun(y,10)});
// Тежина на минутата по часовникот: 02:00–03:00 во март не постои (0), во октомври се живее двапати (2).
const dstW=(day,mm)=>{if(mm<120||mm>=180)return 1;const D=dst(+fromIdx(day).slice(0,4));return day===D.sp?0:day===D.fa?2:1};
// Разлика во минути за смената што почнува на ден i (−60, 0 или +60).
function dstShift(i,c){if(c!=='D'&&c!=='N')return 0;let s0=i*1440+mins(S.t[c][0]),e0=i*1440+mins(S.t[c][1]);if(e0<=s0)e0+=1440;
  let d=0;for(const day of[i,i+1]){const D=dst(+fromIdx(day).slice(0,4)),a=day*1440+120,b=a+60,o=Math.max(0,Math.min(e0,b)-Math.max(s0,a));if(day===D.sp)d-=o;if(day===D.fa)d+=o}return d}

/* ---- часови ---- */
const mins=s=>{const[h,m]=(s||'0:0').split(':').map(Number);return h*60+(m||0)};
const fh=m=>{const h=Math.floor(m/60),r=m%60;return h+' ч'+(r?' '+r+' мин':'')};
function hours(y,m){const a=idx(y+'-'+pad(m)+'-01'),b=idx((m===12?y+1:y)+'-'+pad(m===12?1:m+1)+'-01'),ms=a*1440,me=b*1440;
  const A={wD:0,wN:0,sD:0,sN:0,hD:0,hN:0,xD:0,xN:0,oD:0,eD:0};let cin=0,cinD='',cout=0,coutD='',nD=0,nN=0,nO=0,wd=0;
  for(let i=a;i<b;i++){const w=wday(i);if(w&&w<6)wd++;if(code(i)==='G'&&'DN'.includes(base(i).t)){A.oD+=720;nO++}const E=S.ex[fromIdx(i)];if(E)A.eD+=Math.round(num(E.h)*60)}
  for(let i=a-1;i<b;i++){const c=code(i);if(c!=='D'&&c!=='N')continue;
    let s0=i*1440+mins(S.t[c][0]),e0=i*1440+mins(S.t[c][1]);if(e0<=s0)e0+=1440;
    if(i<a){const x=Math.max(0,Math.min(e0,me)-ms);if(x){cin+=x;cinD=fromIdx(i)}}
    else{c==='D'?nD++:nN++;if(e0>me){cout+=e0-me;coutD=fromIdx(i)}}
    for(let t=Math.max(s0,ms);t<Math.min(e0,me);t+=15){const day=Math.floor(t/1440),mm=t-day*1440,nt=mm>=1320||mm<360;
      const su=wday(day)===0,cat=hol(fromIdx(day))?(su?'x':'h'):su?'s':'w';A[cat+(nt?'N':'D')]+=dstW(day,mm)*Math.min(15,Math.min(e0,me)-t)}}
  return{A,cin,cinD,cout,coutD,nD,nN,nO,wd}}

const sdate=k=>{const[,m,d]=k.split('-').map(Number);return d+' '+MN[m-1]};
function rel(k){const n=idx(k)-idx(todayK());if(n===0)return'денес';if(n===1)return'утре';if(n===-1)return'вчера';if(n===2)return'задутре';return n>0?'за '+n+' дена':'пред '+(-n)+' дена'}
function longDate(k){const i=idx(k);const[y,m,d]=k.split('-').map(Number);return DN[wday(i)]+', '+d+' '+MN[m-1]+' '+y}
function findNext(from,work){for(let i=1;i<=400;i++){const q=fromIdx(idx(from)+i);if(!TY[code(idx(q))].off===work)return q}return null}
const den=v=>{const n=Math.round(v);return(n<0?'−':'')+String(Math.abs(n)).replace(/\B(?=(\d{3})+(?!\d))/g,'.')+' ден.'};
if(!S.vac||!S.vac.y)S.vac={ps:1,y:{}};
if(S.pay&&(+S.pay.fs===215||+S.pay.fs===53.8||+S.pay.fs>=500))S.pay.fs=53.81;
reset();

// Децимални броеви: сите полиња за броеви примаат и запирка и точка (iPhone покажува тастатура со запирка).
(()=>{if(window.__dec)return;window.__dec=1;
const fix=el=>{if(el.type==='number'){el.type='text';el.inputMode='decimal';el.autocomplete='off';el.setAttribute('autocorrect','off');el.spellcheck=false}};
const scan=r=>{if(!r||r.nodeType!==1)return;if(r.matches('input[type=number]'))fix(r);r.querySelectorAll('input[type=number]').forEach(fix)};
document.addEventListener('input',e=>{const t=e.target;if(t&&t.tagName==='INPUT'&&t.inputMode==='decimal'&&t.value.indexOf(',')>=0){const p=t.selectionStart;t.value=t.value.replace(/,/g,'.');try{t.setSelectionRange(p,p)}catch(x){}}},true);
const go=()=>{scan(document.documentElement);new MutationObserver(ms=>ms.forEach(m=>m.addedNodes.forEach(scan))).observe(document.documentElement,{childList:true,subtree:true})};
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',go);else go();})();
