const fs = require('fs');
const src = fs.readFileSync(process.argv[2], 'utf8');
const pure = src.split('PURE-BEGIN')[1].split('// ------------------------------------------------------------------ PURE-END')[0];
const platData = src.match(/var PLATFORMS = ([\s\S]*?);\n\n    var BASE_W/)[1];
const be = src.match(/(function buildExpr[\s\S]*?\n    }\n)/)[1];
const ctx = new Function(`var PLATFORMS=${platData}; var BASE_W=1080, BASE_H=1920;\n${pure}\n${be}\nreturn {scaleZones, zoneHits, trackHit, flushTracker, buildExpr, guideRects};`)();
let fail = 0; const ok=(c,m)=>{ if(!c){fail++;console.log('FAIL',m);} else console.log('pass',m); };
const z = ctx.scaleZones(['tiktok'],1080,1920,true);
// text centered, inside safe area
ok(ctx.zoneHits({x1:200,y1:600,x2:700,y2:800}, z, 1).length===0, 'center text is clear');
// caption at y 1300-1380 -> caution only (between 1260 and 1440)
let h = ctx.zoneHits({x1:200,y1:1300,x2:700,y2:1380}, z, 1);
ok(h.length===1 && h[0].level==='caution', 'TT 1300px text = CAUTION ('+h.map(x=>x.name)+')');
// into bottom blocked -> blocked, caution suppressed
h = ctx.zoneHits({x1:200,y1:1450,x2:700,y2:1500}, z, 1);
ok(h.every(x=>x.level==='blocked') && h.length===1, 'TT 1450px text = BLOCKED only');
// button rail
h = ctx.zoneHits({x1:700,y1:900,x2:800,y2:1000}, z, 1);
ok(h.length===1 && /rail/i.test(h[0].name), 'TT rail hit');
// touching edge exactly (tolerance) is not a hit
ok(ctx.zoneHits({x1:120,y1:240,x2:780,y2:1260}, z, 1).length===0, 'box exactly on safe edges = clear');
// 4K scaling
const z4 = ctx.scaleZones(['tiktok'],2160,3840,false);
ok(ctx.zoneHits({x1:400,y1:2900,x2:1400,y2:3000}, z4, 2).length===1, '4K bottom blocked scales');
ok(z4.every(q=>q.level==='blocked'), 'caution excluded when off');
// multi: same box hits per platform
const zm = ctx.scaleZones(['youtube','tiktok','instagram'],1080,1920,true);
h = ctx.zoneHits({x1:200,y1:1500,x2:700,y2:1560}, zm, 1);
console.log('   multi hits @1500-1560:', h.map(x=>x.platform+':'+x.level+':'+x.name).join(' | '));
ok(h.some(x=>x.platform==='youtube'&&x.level==='blocked') && h.some(x=>x.platform==='tiktok'&&x.level==='blocked') && h.some(x=>x.platform==='instagram'&&x.level==='caution'), 'multi per-platform levels');
// range merging
const tr={}, done=[]; const step=3/30;
[0,0.1,0.2,0.3, 1.0,1.1].forEach(t=>ctx.trackHit(tr,done,'k',{},t,step)); ctx.flushTracker(tr,done);
ok(done.length===2 && done[0].start===0 && Math.abs(done[0].end-0.3)<1e-9 && done[1].start===1.0, 'ranges merge/split');
// expression builder with mocks: outer precomp scaled 50% positioned at (540,960), inner text at (100,200) 
function mkLayer(o){ return Object.assign({ toComp(p){ return [ (p[0]-this.ax)*this.s + this.px, (p[1]-this.ay)*this.s + this.py ]; }, sourceTime(t){return t-this.st;}, sourceRectAtTime(){return this.rect;} }, o); }
const inner = mkLayer({ax:0,ay:0,s:1,px:100,py:200,st:0,rect:{left:0,top:0,width:200,height:50}});
const pre = mkLayer({ax:540,ay:960,s:0.5,px:540,py:960,st:0, source:{layer:(i)=>inner}});
const thisComp = {layer:(i)=>pre};
const evalExpr = (e)=> new Function('thisComp','time', e.replace(/\n(?=\[Math)/,'\nreturn '))(thisComp, 0);
const mn = evalExpr(ctx.buildExpr([2,1],false,false)), mx = evalExpr(ctx.buildExpr([2,1],false,true));
console.log('   nested bounds', mn, mx);
ok(mn[0]===320 && mn[1]===580 && mx[0]===420 && mx[1]===605, 'nested precomp bounds mapped to outer comp');
console.log(fail? fail+' FAILED':'ALL PASSED');
// guide rect subtraction: no caution piece may overlap any blocked rect; total area = union area
function area(rs){ // rasterize at 4px for union area
  const g=new Uint8Array(270*480); rs.forEach(r=>{for(let y=Math.round(r.y1/4);y<Math.round(r.y2/4);y++)for(let x=Math.round(r.x1/4);x<Math.round(r.x2/4);x++)g[y*270+x]=1;}); return g; }
const dump={};
for (const keys of [['youtube'],['tiktok'],['instagram'],['youtube','tiktok','instagram']]) {
  const zs = ctx.scaleZones(keys,1080,1920,true); const g = ctx.guideRects(zs);
  const bad = g.caution.some(c=>g.blocked.some(b=>c.x1<b.x2-0.01&&c.x2>b.x1+0.01&&c.y1<b.y2-0.01&&c.y2>b.y1+0.01));
  const all=area(zs), drawn=area(g.blocked.concat(g.caution)); let diff=0; for(let i=0;i<all.length;i++) if(all[i]!==drawn[i]) diff++;
  ok(!bad && diff===0, keys.join('+')+': caution pieces='+g.caution.length+', no overlap, same coverage');
  dump[keys.join('+')]=g;
}
fs.writeFileSync('/tmp/guiderects.json', JSON.stringify(dump));
console.log(fail? fail+' FAILED':'ALL PASSED (incl. guide)');
