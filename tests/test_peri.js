const a=require('assert'),{IP}=require('../web/js/peri.js'),K=L=>L.filter(z=>!z.off).map(z=>z.k).join();
// 每个周期各一套；没设过的跟日线
const c={per:'d',main:[{k:'MA'}],sub:[{k:'VOL'},{k:'MACD'}]},conf={cells:[c]};IP.seed(conf);
IP.sw(conf,c,'w');a.equal(K(c.sub),'VOL,MACD');c.sub=[{k:'KDJ'}];c.main=[];IP.put(conf,c);
IP.sw(conf,c,'d');a.equal(K(c.sub),'VOL,MACD');a.equal(K(c.main),'MA');IP.sw(conf,c,'w');a.equal(K(c.sub),'KDJ');a.equal(K(c.main),'');
IP.sw(conf,c,'M');a.equal(K(c.sub),'VOL,MACD');c.sub.push({k:'RSI'});a.equal(K(conf.by.d.sub),'VOL,MACD');   // 没 put 就不影响别的周期
IP.sw(conf,c,'fs');c.fsm=[{k:'X'}];c.sub=[{k:'VOL'}];IP.put(conf,c);IP.sw(conf,c,'d');a.equal(K(c.sub),'VOL,MACD');IP.sw(conf,c,'fs');a.equal(K(c.fsm),'X');a.equal(K(c.sub),'VOL');
const h=IP.ghost(conf,'m5',c);h.sub=[];IP.put(conf,h);a.equal(K(conf.by.m5.sub),'');a.equal(c.per,'fs');
// 窗口数：减了再加回来是原来那几个，不够补常用的
let L=[{k:'A'},{k:'B',p:[3]},{k:'C'}];IP.count(L,1,['A','D']);a.equal(K(L),'A');IP.count(L,2,['A','D']);a.equal(K(L),'A,B');a.deepEqual(L[1].p,[3]);IP.count(L,5,['A','D','E']);a.equal(K(L),'A,B,C,D,E');IP.count(L,0,[]);a.equal(K(L),'');
// 换窗口里的指标
L=[{k:'A'},{k:'B'},{k:'C',off:1}];IP.swap(L,'A','B');a.equal(K(L),'B,A');IP.swap(L,'B','Z');a.equal(K(L),'Z,A');IP.swap(L,'A','C');a.equal(K(L),'Z,C');a.equal(L.length,2);
// 分时常驻 VOL、MACD：缺了补上；放不下时排到前面；自己关掉的不管；放得下就不动顺序
L=[{k:'KDJ'}];a.ok(IP.pin(L,9));a.equal(K(L),'VOL,MACD,KDJ');a.ok(!IP.pin(L,9));L=[{k:'X'},{k:'VOL'},{k:'Y'},{k:'MACD'}];a.ok(!IP.pin(L,4));a.ok(IP.pin(L,2));a.equal(K(L),'VOL,MACD,X,Y');L=[{k:'VOL'},{k:'MACD',off:1},{k:'X'}];a.ok(!IP.pin(L,1));a.equal(K(L),'VOL,X');
// 组合：分时和K线分开，套用是拷贝
const d={per:'d',main:[{k:'MA',p:[5]},{k:'B',off:1}],sub:[{k:'VOL'}]},q=IP.pack('甲',d);a.equal(q.fs,0);a.equal(q.main.length,1);const e=IP.use({per:'w',main:[],sub:[]},q);a.ok(IP.same(e,q));e.main[0].p[0]=9;a.equal(q.main[0].p[0],5);a.ok(!IP.same(e,q));
a.ok(!IP.same({per:'fs',fsm:[{k:'MA',p:[5]}],sub:[{k:'VOL'}]},q));console.log('周期指标、窗口数、组合：通过');
