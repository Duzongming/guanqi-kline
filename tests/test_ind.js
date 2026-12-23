const a=require('assert'),{IND}=require('../web/js/ind.js'),{FORMULA}=require('../web/js/formula.js');
let s=7;const r=()=>(s=s*16807%2147483647)/2147483647;const d={o:[],h:[],l:[],c:[],v:[],t:[],a:[]};let p=10;
for(let i=0;i<900;i++){const o=p*(1+(r()-.5)*.02),c=o*(1+(r()-.5)*.06),h=Math.max(o,c)*(1+r()*.01),l=Math.min(o,c)*(1-r()*.01);d.o.push(o);d.c.push(c);d.h.push(h);d.l.push(l);d.v.push(1e5*(1+r()));d.t.push(2+r());d.a.push(1e6);p=c}d.n=900;
const cut=(d,n)=>Object.fromEntries(Object.entries(d).map(([k,v])=>[k,k==='n'?n:v.slice(0,n)]));
let t=Date.now(),k=0;
// 每个指标：截断后面的K线，前面的值不能变（没有用到未来数据）
for(const G of [IND.M,IND.S])for(const n in G){const A=G[n].calc(d,G[n].p),B=G[n].calc(cut(d,700),G[n].p);A.lines.forEach((L,i)=>{a.equal(L.data.length,900,n);for(let j=0;j<700;j++){const x=L.data[j],y=B.lines[i].data[j];a.ok(x!==x&&y!==y||Math.abs(x-y)<1e-6,n+' 用到了未来数据 '+j)}});k++}
const F=IND.F;a.deepEqual(F.ma([1,2,3,4],2).slice(1),[1.5,2.5,3.5]);a.deepEqual(F.hhv([1,3,2,1,0],3),[1,3,3,3,2]);
const m=FORMULA.run('DIF:EMA(CLOSE,12)-EMA(CLOSE,26);DEA:EMA(DIF,9);MACD:(DIF-DEA)*2,COLORSTICK;',d),q=IND.S.MACD.calc(d,[12,26,9]);m.lines.forEach((L,i)=>a.ok(Math.abs(L.data[899]-q.lines[i].data[899])<1e-9));a.equal(m.lines[2].t,'bar');
const kd=FORMULA.run('RSV:=(CLOSE-LLV(LOW,9))/(HHV(HIGH,9)-LLV(LOW,9))*100;K:SMA(RSV,3,1);D:SMA(K,3,1);J:3*K-2*D;',d);a.ok(Math.abs(kd.lines[2].data[899]-IND.S.KDJ.calc(d,[9,3,3]).lines[2].data[899])<1e-6);
for(const x of FORMULA.demo)a.ok(FORMULA.run(x.text,d));a.ok(FORMULA.run(FORMULA.demo[0].text,d).marks.length>3);
a.ok(FORMULA.run('A:=BARSLAST(CROSS(MA(C,5),MA(C,10)));X:HHV(H,A+1);NOT(C>O) OR -1<0;',d));
a.equal(FORMULA.run('X:ZIG(CLOSE,5);',d).lines[0].data.length,900);a.ok(FORMULA.isfut('X:ZIG(3,5);')&&!FORMULA.isfut('X:MA(C,5);'));a.throws(()=>FORMULA.run('X:MA(C,5',d));a.throws(()=>FORMULA.run('X:ABC+1;',d),/没有定义/);
const z=IND.chan(d,4);a.ok(z.bi.length>10&&z.zs.length>1);for(let i=1;i<z.bi.length;i++)a.ok((z.bi[i].p-z.bi[i-1].p)*z.bi[i].t>0);
const c=IND.chips(d,899);a.ok(c.win>=0&&c.win<=1&&c.r90[0]<=c.r70[0]&&c.r90[1]>=c.r70[1]);
require('./chips_check.js')(IND,a);
console.log('指标/公式测试通过',k,'个指标',z.bi.length,'笔',z.seg.length,'段',z.zs.length,'中枢',z.bs.length,'买卖点',Date.now()-t,'ms');
