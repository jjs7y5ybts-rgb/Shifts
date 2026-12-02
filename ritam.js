// „Ритам на смената“: план за сон, дремка, кофеин, светлина, храна и тренинг според смените.
// Правилата се од AASM 2025 (смени), NIOSH и Chellappa 2021; часовите се упростени и може да се сменат во поставките.
const RITAM=(()=>{
  let R;try{R=JSON.parse(localStorage.getItem('ritam-v1'))}catch(e){}
  R=Object.assign({com:30,need:7.5,bed:'23:00',wake:'07:30',nap:90,prep:45},R||{});
  const save=()=>{try{localStorage.setItem('ritam-v1',JSON.stringify(R))}catch(e){}};
  const tm=s=>{const[h,m]=String(s||'0:0').split(':').map(Number);return h*60+(m||0)};
  const hhmm=m=>{m=((Math.round(m)%1440)+1440)%1440;return String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0')};
  function dtype(i){const c=code(i);if(c==='B')return'B';if(c==='D'||c==='N')return c;const b=base(i);
    if(c==='R'&&b.t==='R'&&b.r===1)return'R1';return'F'}
  // блокови за денот i, во минути од почетокот на денот i (може да излезат надвор од 0–1440)
  function plan(i){const t=dtype(i),nt=dtype(i+1),B=[],E=[];
    const Ds=tm(S.t.D[0]),De=tm(S.t.D[1]),Ns=tm(S.t.N[0]),Ne=tm(S.t.N[1])+1440,com=+R.com||0,need=(+R.need||7.5)*60,prep=+R.prep||45,nap=+R.nap||90;
    const add=(r,a,b,lab,k)=>B.push({r,a,b,t:lab,k:k||r});const ev=(m,lab,ic)=>E.push({m,t:lab,ic});
    // главен сон оваа ноќ (легнуваш денес, стануваш утре)
    let bed=null,wake=null;
    if(t!=='N'){
      if(nt==='D'){wake=1440+Ds-com-prep;bed=wake-need;}
      else if(t==='D'&&nt==='N'){bed=22*60+30;wake=1440+7*60+30;}
      else{bed=tm(R.bed);if(bed<12*60)bed+=1440;wake=Math.max(bed+need,1440+tm(R.wake));}
      if(t==='R1')bed=Math.min(bed,22*60+30),wake=Math.max(wake,bed+need);
      add('sleep',bed,wake,'Спиење','sleep');ev(wake,'Стани','⏰');ev(bed-60,'Пригушено светло, без екран','🌙');ev(bed,'Легни','😴');
      add('light',bed-60,bed,'Пригушено светло','dim');
      const cafStop=bed-360;ev(cafStop,'Последно кафе','☕');
    }
    if(t==='D'){add('work',Ds-com,Ds,'Пат','com');add('work',Ds,De,'Дневна смена','shift');add('work',De,De+com,'Пат','com');
      add('light',Ds-com,Ds+120,'Утринско светло','seek');add('caf',Ds-com-prep,bed-360,'Кофеин ОК','ok');
      add('food',De+com+15,De+com+60,'Вечера','meal');ev(De,'Крај на смената','🏁');}
    if(t==='N'){const wk=7*60+30,napEnd=Ns-com-60,napStart=napEnd-nap,post=Ne+com+30;
      add('gym',10*60+30,12*60,'Тренинг (по план)','gym');ev(10*60+30,'Тренинг ако е по план, па ручек','🏋️');
      add('caf',wk,10*60,'Кофеин ОК','ok');add('caf',napEnd,post-360,'Кофеин, мали дози','ok');
      add('sleep',napStart,napEnd,'Дремка пред ноќна','nap');ev(napStart,'Дремка '+nap+' мин (тивко, темно)','😴');ev(napEnd,'Стани од дремката, кафе','☕');
      add('food',Ns-com-45,Ns-com,'Главен оброк','meal');ev(Ns-com-45,'Главен оброк пред смената','🍽️');
      add('work',Ns-com,Ns,'Пат','com');add('work',Ns,Ne,'Ноќна смена','shift');add('work',Ne,Ne+com,'Пат дома','com');
      add('light',Ns,1440+3*60,'Силно светло','seek');add('light',1440+3*60,Ne+com+30,'Помалку светло','dim');
      add('food',23*60,23*60+30,'Лесна ужина','snack');add('food',1440,1440+6*60,'Кујната затворена','closed');
      ev(23*60,'Лесна ужина (протеин, овошје)','🍎');ev(1440,'Кујната затворена до 06:00','🚫');ev(post-360,'Последно кафе за смената','☕');
      ev(Ne,'Крај на смената. Пред мотор: „Спремен за возење?“','🏍️');}
    if(t==='R1'){const s0=tm(S.t.N[1])+com+30,s1=s0+270;
      add('sleep',s0,s1,'Сон по ноќна','sleep');add('light',s1,16*60,'Излези на дневно светло','seek');
      add('caf',s1,(bed||22*60+30)-360,'Кофеин, мало','ok');add('food',s1+15,s1+60,'Прв оброк','meal');
      ev(s0,'Спиј 4–5 ч, темна соба, тапи за уши','😴');ev(s1,'Стани, оброк, па надвор на светло и прошетка','🚶');}
    if(t==='F'){add('gym',10*60+30,12*60,'Тренинг (по план)','gym');ev(10*60+30,'Тренинг ако е по план','🏋️');}
    if(t==='F'||t==='B'){const wk=(function(){const p=plan0(i-1);return p?p-1440:tm(R.wake)})();
      add('light',wk,wk+60,'Утринско светло','seek');if(bed!==null)add('caf',wk,bed-360,'Кофеин ОК','ok');}
    return{t,nt,B,E}}
  // кога стануваш денес (од сонот на претходниот ден)
  function plan0(i){const t=dtype(i);if(t==='N')return null;const p=plan(i);const s=p.B.find(b=>b.k==='sleep'&&b.b>1440);return s?s.b:null}
  function view(i){const out=[],ev=[];[[i-1,-1440],[i,0]].forEach(([d,off])=>{const p=plan(d);
      p.B.forEach(b=>{const a=Math.max(0,b.a+off),e=Math.min(1440,b.b+off);if(e>a)out.push(Object.assign({},b,{a,b:e}))});
      p.E.forEach(x=>{const m=x.m+off;if(m>=0&&m<1440)ev.push(Object.assign({},x,{m}))})});
    ev.sort((a,b)=>a.m-b.m);return{t:dtype(i),B:out,E:ev}}
  // проценка на замор 0–100 по половина час (не е валидиран модел)
  function fatigue(i){const sl=[];[i-2,i-1,i].forEach(d=>{const p=plan(d),off=(d-i)*1440;p.B.filter(b=>b.r==='sleep').forEach(b=>sl.push([b.a+off,b.b+off]))});
    sl.sort((a,b)=>a[0]-b[0]);const out=[];for(let m=0;m<1440;m+=30){const asleep=sl.some(s=>m>=s[0]&&m<s[1]);if(asleep){out.push(0);continue}
      let last=-2880;sl.forEach(s=>{if(s[1]<=m)last=Math.max(last,s[1])});const aw=(m-last)/60,h=m/60;
      let f=Math.min(70,aw*3.2);if(h>=2&&h<6)f+=30;else if(h>=0&&h<2)f+=15;else if(h>=14&&h<16)f+=8;out.push(Math.max(0,Math.min(100,Math.round(f))))}
    return out}
  function nowTip(){const i=idx(todayK()),v=view(i),now=new Date(),m=now.getHours()*60+now.getMinutes();
    const cur=v.B.find(b=>(b.k==='shift'||b.k==='sleep'||b.k==='nap')&&m>=b.a&&m<b.b);const nx=v.E.find(e=>e.m>m);
    return{cur:cur?cur.t+' до '+hhmm(cur.b):'',next:nx?hhmm(nx.m)+' '+nx.t:''}}
  return{R,save,plan,view,fatigue,nowTip,dtype,hhmm,tm}})();
