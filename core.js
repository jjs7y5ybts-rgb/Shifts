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
S=Object.assign(DEF(),S&&S.t?S:{});S.pay=Object.assign(DEF().pay,S.pay);S.ex=S.ex||{};S.baj=S.baj||{};S.g8=S.g8||{};S.pay.k=Object.assign(DEF().pay.k,S.pay.k);
const save=()=>{try{localStorage.setItem('smeni-v2',JSON.stringify(S))}catch(e){}};

/* ---- периоди и циклус ---- */
const inPer=i=>S.per.find(p=>p.f&&p.t&&idx(p.f)<=i&&i<=idx(p.t));
const restLen=i=>inPer(i)?S.restV:S.rest;
// Цена на ден одмор (G): фиксен одмор во зимски/летен период (S.g8) = пон–пет без празници, 8 ч и 1 ден;
// сите други (и дополнителни денови во периодот) = смената, 12 ч и „ps“ дена.
const vacCost=i=>{if(code(i)!=='G')return null;const bt=base(i).t;if(S.g8[fromIdx(i)]&&inPer(i)){const w=wday(i),wk=w>0&&w<6&&!hol(fromIdx(i));return{m:wk?480:0,d:wk?1:0,per:1,wk,bt}}return'DN'.includes(bt)?{m:720,d:num(S.vac.ps)||1,per:0,wk:1,bt}:null};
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
/* ноќната од вчера уште трае (пред крајот, на пр. 07:00) */
const onNight=()=>{try{const e=mins(S.t.N[1]);if(e>mins(S.t.N[0]))return false;const n=new Date();return code(idx(todayK())-1)==='N'&&n.getHours()*60+n.getMinutes()<e}catch(x){return false}};
const fh=m=>{const h=Math.floor(m/60),r=m%60;return h+' ч'+(r?' '+r+' мин':'')};
function hours(y,m){const a=idx(y+'-'+pad(m)+'-01'),b=idx((m===12?y+1:y)+'-'+pad(m===12?1:m+1)+'-01'),ms=a*1440,me=b*1440;
  const A={wD:0,wN:0,sD:0,sN:0,hD:0,hN:0,xD:0,xN:0,oD:0,eD:0};let cin=0,cinD='',cout=0,coutD='',nD=0,nN=0,nO=0,wd=0;
  for(let i=a;i<b;i++){const w=wday(i);if(w&&w<6)wd++;{const vc=vacCost(i);if(vc&&vc.m){A.oD+=vc.m;nO++}}const E=S.ex[fromIdx(i)];if(E)A.eD+=Math.round(num(E.h)*60)}
  for(let i=a-1;i<b;i++){const c=code(i);if(c!=='D'&&c!=='N')continue;
    let s0=i*1440+mins(S.t[c][0]),e0=i*1440+mins(S.t[c][1]);if(e0<=s0)e0+=1440;
    if(i<a){const x=Math.max(0,Math.min(e0,me)-ms);if(x){cin+=x;cinD=fromIdx(i)}}
    else{c==='D'?nD++:nN++;if(e0>me){cout+=e0-me;coutD=fromIdx(i)}}
    for(let t=Math.max(s0,ms);t<Math.min(e0,me);t+=15){const day=Math.floor(t/1440),mm=t-day*1440,nt=mm>=1320||mm<360;
      const su=wday(day)===0,cat=hol(fromIdx(day))?(su?'x':'h'):su?'s':'w';A[cat+(nt?'N':'D')]+=dstW(day,mm)*Math.min(15,Math.min(e0,me)-t)}}
  return{A,cin,cinD,cout,coutD,nD,nN,nO,wd}}

/* ---- плата (ја користат Смени и Буџет) ---- */
const ROWS=[['wD','Дневни (работен ден)','#f5b301'],['wN','Ноќни (работен ден)','#4b4ee0'],['sD','Недела – дневни','#f08a24'],['sN','Недела – ноќни','#7b4fd6'],['hD','Празник – дневни','#e0453a'],['hN','Празник – ноќни','#a3214a'],['xD','Празник во недела – дневни','#c81d6b'],['xN','Празник во недела – ноќни','#6e1342'],['oD','Одмор (12 ч смена / 8 ч во период)','#119c94'],['eD','Дополнителни часови (обука)','#2f80ed']];
function rates(y,m){return(y>2026||(y===2026&&m>=7))?[['Пензиско и инвалидско',19.9],['Здравствено',7.5],['Невработеност',0.5],['Дополнително (повреда/болест)',0.1]]:[['Пензиско и инвалидско',18.8],['Здравствено',7.5],['Невработеност',1.2],['Дополнително (повреда/болест)',0.5]]}
// Пресметка на плата за месец (ја користат табот Плата и годишниот преглед).
function payCalc(y,m){const R=hours(y,m),P=S.pay,b=num(P.b),fond=R.wd*8,rate=fond?b/fond:0;
  let gross=0,sg=0;const items=ROWS.filter(([k])=>R.A[k]).map(([k,l,c])=>{const k1=num(P.k[k]),v=R.A[k]/60*rate*k1;gross+=v;if('wshx'.includes(k[0]))sg+=v;return{k,l,c,k1,v}});
  const sm=sg*0.05;gross+=sm;const pct=Math.min(num(P.y)*num(P.mt),num(P.mx)),mt=gross*pct/100,G=gross+mt;
  const base=G>0?Math.min(G,69141*16):0,contrib=rates(y,m).map(([n,r])=>[n,r,base*r/100]),C=contrib.reduce((a,x)=>a+x[2],0);
  const tax=Math.max(0,(G-C-num(P.la))*0.1),net=G-C-tax;
  const fk=y+'-'+pad(m),fm=(P.fm||{})[fk],nh=(R.A.wN+R.A.sN+R.A.hN+R.A.xN)/60,hasM=fm!==undefined&&fm!=='',food=hasM?num(fm):num(P.fs)*nh,impl=nh?num(fm)/nh:0;
  const bb=Math.min(b,69141*16),bn=b-bb*0.28-Math.max(0,(b-bb*0.28-num(P.la))*0.1),df=net-bn,dp=bn?df/bn*100:0;
  return{R,P,b,fond,rate,items,sm,pct,mt,G,contrib,C,tax,net,fm,nh,hasM,food,impl,bn,df,dp}}

/* ---- буџет (ги користат Буџет и почетната) ---- */
const BKEY='budzet-v1',BDEFC=[['🛒','Храна и маркет',15000],['⛽','Гориво',5000],['👧','Деца',4000],['💊','Здравје',1500],['🎉','Излегување',3000],['📦','Друго',3000]];
function budLoad(){let B;try{B=JSON.parse(localStorage.getItem(BKEY))}catch(e){}
  return Object.assign({cats:BDEFC.map((c,i)=>({id:i+1,ic:c[0],n:c[1],plan:c[2]})),sp:{},inc:{},payOv:{},lag:true,goal:''},B||{})}
const ym=(y,m)=>y+'-'+pad(m);
// Плата што легнува во месецот (од Смени, или рачно внесена).
function budSalary(B,y,m){let sy=y,sm=m;if(B.lag){sm--;if(sm<1){sm=12;sy--}}
  const ov=B.payOv[ym(y,m)];
  if(ov!==undefined&&ov!=='')return{a:num(ov),man:1,sm,sy};
  if(!num(S.pay.b))return{a:0,none:1,sm,sy};
  const p=payCalc(sy,sm);return{a:p.net+p.food,net:p.net,food:p.food,sm,sy}}
// Сметки за месецот од „Сметки за домот“ (null ако нема).
function budBills(y,m){let D;try{D=JSON.parse(localStorage.getItem('smetki-v1'))}catch(e){}
  if(!D||!D.bills||!D.bills.length)return null;const k=ym(y,m),P=(D.pay||{})[k]||{};
  return D.bills.filter(b=>(!b.from||b.from<=k)&&(!b.to||k<b.to)).map(b=>{const r=P[b.id]||{},a=r.a!=null&&r.a!==''?num(r.a):num(b.amt);return{n:b.n,ic:b.ic,a,paid:!!r.paid,day:b.day}}).sort((a,b)=>a.day-b.day)}
function budSum(B,y,m){const k=ym(y,m),sal=budSalary(B,y,m),extra=B.inc[k]||[],inc=sal.a+extra.reduce((a,x)=>a+num(x.a),0);
  const bl=budBills(y,m),bT=(bl||[]).reduce((a,b)=>a+b.a,0),bU=(bl||[]).filter(b=>!b.paid).reduce((a,b)=>a+b.a,0);
  const sp=B.sp[k]||[],by={};sp.forEach(s=>by[s.c]=(by[s.c]||0)+num(s.a));
  const spent=sp.reduce((a,s)=>a+num(s.a),0),planR=B.cats.reduce((a,c)=>a+Math.max(0,num(c.plan)-(by[c.id]||0)),0),free=inc-bT-spent;
  return{k,sal,extra,inc,bl,bT,bU,sp,by,spent,planR,free,end:free-planR}}

const sdate=k=>{const[,m,d]=k.split('-').map(Number);return d+' '+MN[m-1]};
function rel(k){const n=idx(k)-idx(todayK());if(n===0)return'денес';if(n===1)return'утре';if(n===-1)return'вчера';if(n===2)return'задутре';return n>0?'за '+n+' дена':'пред '+(-n)+' дена'}
function longDate(k){const i=idx(k);const[y,m,d]=k.split('-').map(Number);return DN[wday(i)]+', '+d+' '+MN[m-1]+' '+y}
function findNext(from,work){for(let i=1;i<=400;i++){const q=fromIdx(idx(from)+i);if(!TY[code(idx(q))].off===work)return q}return null}
const den=v=>{const n=Math.round(v);return(n<0?'−':'')+String(Math.abs(n)).replace(/\B(?=(\d{3})+(?!\d))/g,'.')+' ден.'};
if(!S.vac||!S.vac.y)S.vac={ps:1,y:{}};
/* година за одмор: почнува на S.vac.rs (стандардно 1 јуни), 26 дена */
if(!S.vac.rs)S.vac.rs='06-01';
if(!S.vac.v2){Object.values(S.vac.y).forEach(v=>{if(v&&+v.ent===20)v.ent=26});S.vac.v2=1;save()}
S.per.forEach(p=>{if(p.n==='Зимски одмор')p.n='Зимски циклус';else if(p.n==='Летен одмор')p.n='Летен циклус'});
const vYear=k=>{const y=+k.slice(0,4);return k.slice(5)>=S.vac.rs?y:y-1};
const vLab=y=>y+'/'+String(y+1).slice(2);
const vEnd=y=>fromIdx(idx((y+1)+'-'+S.vac.rs)-1);
const VDEF=()=>({ent:26,car:0,man:[]});
if(S.pay&&(+S.pay.fs===215||+S.pay.fs===53.8||+S.pay.fs>=500))S.pay.fs=53.81;
reset();

// Децимални броеви: сите полиња за броеви примаат и запирка и точка (iPhone покажува тастатура со запирка).
(()=>{if(window.__dec)return;window.__dec=1;
const fix=el=>{if(el.type==='number'){el.type='text';el.inputMode='decimal';el.autocomplete='off';el.setAttribute('autocorrect','off');el.spellcheck=false}};
const scan=r=>{if(!r||r.nodeType!==1)return;if(r.matches('input[type=number]'))fix(r);r.querySelectorAll('input[type=number]').forEach(fix)};
document.addEventListener('input',e=>{const t=e.target;if(t&&t.tagName==='INPUT'&&t.inputMode==='decimal'&&t.value.indexOf(',')>=0){const p=t.selectionStart;t.value=t.value.replace(/,/g,'.');try{t.setSelectionRange(p,p)}catch(x){}}},true);
const go=()=>{scan(document.documentElement);new MutationObserver(ms=>ms.forEach(m=>m.addedNodes.forEach(scan))).observe(document.documentElement,{childList:true,subtree:true})};
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',go);else go();})();
