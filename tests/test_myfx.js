// 自定义公式引擎：通达信导入公式常见的写法
const a=require('assert'),{FORMULA:F}=require('../web/js/formula.js');
const n=6,o={n,o:[10,10,11,12,12,12],h:[10,11,12.1,12,12,12],l:[10,10,11,12,12,12],c:[10,11,12.1,12,12,12],v:[1,1,2,3,4,5],a:[1,1,1,1,1,1],dt:[1,1,2,2,3,3],lm:[0,1,1,0,0,0],soft:1},L=(t,x)=>F.run(t,{...o,...x}).lines.map(l=>l.data);
a.deepEqual(L('X:C>=ZTPRICE(REF(C,1),0.1);')[0],[0,1,1,0,0,0]);
a.equal(L('X:DTPRICE(9.99,0.1);')[0][0],8.99);
a.deepEqual(L('X:DVOL;Y:DCLOSE;'),[[2,2,5,5,9,9],[11,11,12,12,12,12]]);
a.equal(F.run("DRAWTEXT_FIX(1,0,0,0,'甲')COLORRED;",o).fix[0].c,'#ff3b3b');
{const r=F.run('HAN:=1;Y:=STICKLINE(C>11,1,2,3,0);STICKLINE(C>11,1,2,3,0)*HAN,COLORRED;涨幅%:Y;',o);a.equal(r.sticks.length,8);a.equal(r.sticks[7].c,'#ff3b3b');a.deepEqual(r.lines[0].data,[0,0,1,1,1,1])}
a.equal(F.run('DRAWICON(C>11,C,1),NODRAW;A:1;',o).marks.length,0);
{const r=F.run("A:C;B:GPJYVALUE(25,1,0);DRAWTEXT_FIX(1,0,0,0,CON2STR(BUYVOL,1));",o);a.equal(r.miss.length,2);a.equal(r.fix[0].t,'--')}
a.throws(()=>F.run('B:GPJYVALUE(25,1,0);',o),/云端/);a.throws(()=>F.run('A:C;B:BUYVOL;',{...o,soft:0}),/内外盘/);
a.deepEqual(L("X:CODELIKE('30');Y:CODELIKE('60');Z:NAMELIKE('ST');",{lr:.1}).map(z=>z[0]),[0,1,0]);a.deepEqual(L("X:CODELIKE('30');Y:CODELIKE('60');Z:NAMELIKE('ST');",{code:'300001',name:'ST某某'}).map(z=>z[0]),[1,0,1]);
a.deepEqual(L('X:ZIG(3,5);'),L('X:ZIG(C,5);'));a.ok(F.isfut('X:DCLOSE;'));
a.deepEqual(L('X:XMA(C,3);')[0].map(x=>+x.toFixed(4)),[10.5,11.0333,11.7,12.0333,12,12]);a.ok(F.isfut('X:XMA(C,25);'));
a.deepEqual(L('X:BARSTATUS;Y:-0.3.0.3;Z:C,LINETHICK0;')[0],[1,0,0,0,0,2]);a.equal(L('Y:-0.3.0.3;')[0][0],-.3);
a.equal(F.run('STICKLINE(C>11,1,2,3,0),RGB(120,40,40);',o).sticks[0].c,'#782828');
{const r=F.run("DRAWNUMBER_FIX(ISLASTBAR,0.5,0.1,1,C);DRAWRECTREL(133,CONST(C),159,1000,RGB(255,0,0));",o);a.deepEqual([r.fix[0].t,r.fix[0].r],['12.00',true]);a.deepEqual(r.rect,[[133,12,159,1000,'#ff0000']])}
{const g=[],R=(x,l,w)=>(g.push([x,l,w]),o.c);F.run('A:"KDJ.J"(9,3,3);B:KDJ.K(9,3,3);C1:"MACD.DIF";',o,null,R);a.deepEqual(g,[['KDJ','J',[9,3,3]],['KDJ','K',[9,3,3]],['MACD','DIF',undefined]])}
a.equal(L('X:DYNAINFO(13);')[0][0],0);
if(require('fs').existsSync(__dirname+'/../data/tdxsrc')){const jv=k=>k?[N,2200,3600,4800,6000,7200]:[N,2,3,4,5,6],N=NaN,t=require('fs').readFileSync(__dirname+'/../data/tdxsrc/开盘竞价比.txt','utf8'),r=F.run(t,{...o,jv,jw:()=>0,cap:o.c.map(()=>1e4)}),g=k=>r.lines.find(l=>l.name===k).data;
  a.deepEqual(r.lines.slice(0,6).map(l=>l.name),['竞价涨幅%','竞价量','竞价额','竞价换手%','竞昨比%','竞价量比']);a.deepEqual(g('竞价量').slice(1),[2,3,4,5,6]);a.deepEqual(g('竞价额').slice(1),[2200,3600,4800,6000,7200]);
  a.equal(g('竞昨比%')[5],150);a.equal(g('竞价换手%')[5],6);a.equal(g('竞价昨量比')[5],1.2);a.ok(Math.abs(g('竞价量比')[5]-6/(11/1200))<1e-9);a.equal(r.miss.length,0);
  a.match(F.run('A:C;B:GPJYVALUE(25,1,0);',{...o,jv:()=>o.c.map(()=>N),jw:()=>1}).miss[0],/正在取/);a.match(F.run('A:C;B:GPJYVALUE(6,1,1);',{...o,jv}).miss[0],/云端/)}
if(require('fs').existsSync(__dirname+'/../data/tdxsrc')){const t=require('fs').readFileSync(__dirname+'/../data/tdxsrc/竞价金额.txt','utf8'),N=NaN,x={...o,jv:k=>k?[N,2,3,4,5,6]:[N,2,3,4,5,6],jw:()=>0},g=(r)=>r.lines.find(l=>l.name==='竞价换手').data[5];a.equal(g(F.run(t,{...x,ff:o.c.map(()=>2e4)})),3);a.ok(Number.isNaN(g(F.run(t,x))))}
if(require('fs').existsSync(__dirname+'/../data/tdxsrc')){const R=n=>require('fs').readFileSync(__dirname+'/../data/tdxsrc/'+n+'.txt','utf8'),x={...o,kind:'A',sides:()=>[300,100],age:6798,tot:o.c.map(()=>1e8),lt:4e8,ffz:2e8,dyb:'安徽',gnb:'甲 乙',hy:'软件',xs:{10001:'甲 乙',10010:'龙头',10020:'软件'}},f=(t,y)=>F.run(t,y||x);
  let r=f("A:C;DRAWTEXT_FIX(1,0,0,0,CON2STR(BUYVOL/(BUYVOL+SELLVOL)*100,1));DRAWTEXT_FIX(1,0,0,0,CON2STR(DYNAINFO(22),0));DRAWTEXT_FIX(1,0,0,0,CON2STR(FINANCE(42),0));DRAWTEXT_FIX(1,0,0,0,EXTERNSTR(1,10020));DRAWTEXT_FIX(1,0,0,0,STRCAT(DYBLOCK,GNBLOCK));B:FINONE(266,0,0)/100000000;");
  a.deepEqual(r.fix.map(z=>z.t),['75.0','100','6798','软件','安徽甲 乙']);a.equal(r.lines[1].data[0],2);a.equal(r.miss.length,0);
  r=f("A:C;DRAWTEXT_FIX(1,0,0,0,EXTERNSTR(1,10020));B:BUYVOL;",{...x,xs:undefined,sides:()=>undefined});a.equal(r.fix[0].t,'--');a.deepEqual(r.miss,['名称隐藏时不显示概念、主营','正在取内外盘…'])}
// 公式宝库里常见的写法：不间断空格、没配对的注释、空参数、少分号、多余的线、文字拼接、跨周期引用
a.deepEqual(L('X:C>11\u00a0AND\u00a0C>12;{没写完 Y:1;')[0],[0,0,1,0,0,0]);a.equal(F.run('A:C;DRAWTEXT_FIX(1,0,0,1,),COLOR333333;',o).fix.length,0);
a.equal(L('A:C,REF(C,1),COLORRED;B:1,POINTDOT,\n D:2;').length,3);a.equal(F.run("DRAWTEXT(C>12,L,''+H+'元');",o).marks[0].t,'12.10元');a.equal(F.run("DRAWTEXT(C>11,L,VARCAT('价',VAR2STR(C,1)));",o).marks[1].t,'价12.0');
a.equal(F.run("A:C;DRAWTEXT_FIX(1,0,0,0,'http://x');",o).fix[0].t,'http://x');
{const w={...o,dt:[1241202,1241203,1241206,1241209,1241210,1250102]};a.deepEqual(L('X:C#WEEK;Y:O#MONTH;Z:H#YEAR;',w),[[12.1,12.1,12.1,12,12,12],[10,10,10,10,10,12],[12.1,12.1,12.1,12.1,12.1,12]]);a.ok(F.isfut('X:C#WEEK;'))}
a.deepEqual(L('X:FILTERX(C>11,2);')[0],[0,0,1,0,0,1]);a.deepEqual(L('X:EXISTR(C>12,2,1);')[0],[0,0,0,1,1,0]);a.deepEqual(L('X:AMA(C,1);')[0],o.c);a.equal(F.run('DRAWSL(C>12,L,0,5,1),COLORRED;',o).segs[0].d,1);a.ok(F.run('DRAWTEXT(C>99,L,1);',o).quiet);
console.log('自定义公式引擎：通过');
