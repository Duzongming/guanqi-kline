// 由 test_tdxind.py 调用：每个通达信指标都算一遍；砍掉后面的K线，前面的值不能变
const a=require('assert'),{TDX:T}=require('../web/js/tdx.js'),{IND}=require('../web/js/ind.js'),{FORMULA:F}=require('../web/js/formula.js');
T.load(JSON.parse(require('fs').readFileSync(process.argv[2],'utf8')));
let s=7;const r=()=>(s=s*16807%2147483647)/2147483647,n=900,g={pk:'d',n},bars=[],xi=[];for(const k of ['o','h','l','c','v','t','a','ak','i0','i1','dt'])g[k]=[];let p=10;
for(let i=0;i<n;i++){const o=p*(1+(r()-.5)*.02),c=o*(1+(r()-.5)*.06),h=Math.max(o,c)*(1+r()*.01),l=Math.min(o,c)*(1-r()*.01),v=1e7*(1+r()),m=v*(h+l+c)/3;for(const [k,x] of Object.entries({o,c,h,l,v,t:v/5e8*100,a:m,ak:m,i0:i,i1:i,dt:0}))g[k].push(x);const b=[];b[11]=i+1;b[18]=20230101;bars.push(b);const x=3000+i+r()*50;xi.push([x,x+20,x-20,x+5,3e8,4e11,1000+r()*3000|0,1000+r()*3000|0,4e11,5e11,3e10,1e11,900,910,890,905]);p=c}
const st={kind:'A',bars,o:{},dp:2,tf:'d',xi,mins:{}},d=T.ctx(g,st),C=600,g2={};for(const k in g)g2[k]=Array.isArray(g[k])?g[k].slice(0,C):g[k];g2.n=C;const d2=T.ctx(g2,{...st,bars:bars.slice(0,C),xi:xi.slice(0,C)});
let ok=0,no=0,fut=0;const LAST=['SKSD','VOL-TDX','AMO-TDX','JSJG'];
for(const q of T.L){if(q.no){no++;continue}const t=Date.now(),A=T.calc(q.k,d),B=T.calc(q.k,d2);a.ok(!A.err&&!B.err,q.n+' '+A.err);a.ok(Date.now()-t<800,q.n+' 太慢');const vis=A.lines.length+A.sticks?.length+A.marks?.length+A.bands?.length+A.kl?.length;if(!LAST.includes(q.n))a.ok(vis!==0,q.n+' 什么都没画');if(q.fut){fut++;ok++;continue}ok++;if(LAST.includes(q.n))continue;
A.lines.forEach(l=>{const m=B.lines.find(z=>z.name===l.name);a.ok(m,q.n+l.name);for(let i=0;i<C;i++){const x=l.data[i],y=m.data[i];a.ok(x!==x&&y!==y||Math.abs(x-y)<=1e-6*Math.max(1,Math.abs(x)),q.n+' 用到了未来K线 '+l.name+' '+i)}})}
const S=IND.S,cmp=(k,b)=>b.lines.forEach((l,i)=>{const x=T.calc('t:'+k,d,b.p).lines[i].data;for(let j=400;j<n;j++)a.ok(Math.abs(l.data[j]-x[j])<1e-3,k+' 和内置算法不一致')});
for(const [k,q] of [['MACD',[12,26,9]],['KDJ',[9,3,3]],['RSI',[6,12,24]],['DMI',[14,6]],['CCI',[14]],['CR',[26,10,20,40,62]],['TRIX',[12,9]],['BIAS',[6,12,24]],['SKDJ',[9,3]]])cmp(k,{...S[k].calc(d,q),p:q});
const W=(t,x)=>F.run(t,{...d,...x}).lines[0].data.map(v=>v!==v?null:+v.toFixed(4)),k5={n:5,c:[1,2,3,2,1],h:[1,2,3,2,1],l:[1,2,3,2,1],o:[1,2,3,2,1]};
a.deepEqual(W('BACKSET(C>2,2);',k5),[0,1,1,0,0]);a.deepEqual(W('REFX(C,1);',k5),[2,3,2,1,1]);a.deepEqual(W('BARSNEXT(C>2);',k5),[2,1,0,0,0]);a.deepEqual(W('ZIG(C,10);',k5),[1,2,3,2,1]);a.deepEqual(W('REF(C,BARSCOUNT(C));',k5),[1,1,1,1,1]);
const w=F.run('W:WINNER(COST(50));A:WINNER(0.01);B:WINNER(HHV(H,0)*1.1);',d).lines;a.ok(Math.abs(w[0].data[899]-.5)<.01&&w[1].data[899]===0&&w[2].data[899]>.999);
a.throws(()=>F.run('X:L2_AMO(0,2);',d),/Level-2/);
console.log('通达信指标',T.L.length,'个：能用',ok,'（其中会改画',fut,'），不能用',no);
