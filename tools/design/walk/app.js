// Plays what page.py packed: cuts from cut.py, assembly moves, pictures. Nothing here knows any particular product.
{
const $=i=>document.getElementById(i),V=(x,y,z)=>new THREE.Vector3(x,y,z),PI=Math.PI,lerp=(a,b,t)=>a+(b-a)*t,cl=(x,a=0,b=1)=>Math.min(b,Math.max(a,x)),ease=t=>t*t*(3-2*t);
const D=JSON.parse($('data').textContent),calm=matchMedia('(prefers-reduced-motion: reduce)').matches;
const LOOK={steel:[0xb3b5b8,.75,.36],alu:[0xc3c8ce,.7,.38],brass:[0xc9a04a,.9,.32],black:[0x2b2e31,.25,.42],rubber:[0x1b1b1b,0,.75],white:[0xf1eee6,0,.6],plastic:[0x8fa3bd,0,.45],hot:[0xd2452a,0,.5],grey:[0x8d9094,0,.55]};
const CUTC=0xe0632f,CUTB=0xb5421a,SLICE=[0x8fa9c4,0xe0a77d,0x9dbd8c,0xc9a7cf,0xe3cc79,0x86bdb8,0xd99a9a,0xb7b19c].map(c=>new THREE.Color(c).convertSRGBToLinear().getHex());
// ---------- scene
const ren=new THREE.WebGLRenderer({canvas:$('c'),antialias:true,alpha:true});ren.outputEncoding=THREE.sRGBEncoding;ren.toneMapping=THREE.ACESFilmicToneMapping;ren.toneMappingExposure=1.05;
const scene=new THREE.Scene(),cam=new THREE.PerspectiveCamera(26,1,1,6000);cam.up.set(0,0,1);
const ctl=new THREE.OrbitControls(cam,ren.domElement);ctl.enableDamping=!calm;ctl.dampingFactor=.12;
{const env=new THREE.Scene();env.background=new THREE.Color(0x8d9093);const box=(x,y,z,sx,sy,sz,c)=>{const m=new THREE.Mesh(new THREE.BoxGeometry(sx,sy,sz),new THREE.MeshBasicMaterial({color:c}));m.position.set(x,y,z);env.add(m)};
 box(0,-6,14,26,9,.5,0xffffff);box(-16,-12,6,.5,10,9,0xf2f4f6);box(16,-10,7,.5,9,8,0xdfe3e6);box(0,-18,3,14,.5,3,0xffffff);box(0,0,-14,40,40,.5,0x4c4e50);
 const p=new THREE.PMREMGenerator(ren);scene.environment=p.fromScene(env,.03).texture;p.dispose()}
const sun=new THREE.DirectionalLight(0xffffff,1.1);sun.position.set(-40,-90,120);scene.add(sun);
const world=new THREE.Group();scene.add(world);
// ---------- materials that hide what a tool has removed so far, and the slice of the cut-away
const SEC={value:0},S1={value:new THREE.Vector4()},S2={value:new THREE.Vector4()};
const slice=(n1,d1,n2,d2)=>{S1.value.set(...n1,d1);if(n2)S2.value.set(...n2,d2);else S2.value.set(0,0,0,-1)};
const GL=`varying vec3 vMp;varying vec3 vWp;varying float vS;uniform float uSec;uniform vec4 uS1,uS2;uniform int uMode;uniform float uA,uB,uX,uK,uN;uniform vec2 uC;uniform vec3 uTip,uDir;
void hideCut(){ if(uSec>.5&&dot(vWp,uS1.xyz)>uS1.w&&dot(vWp,uS2.xyz)>uS2.w)discard; if(uMode==0)return; float r=length(vMp.yz-uC);
 if(uMode==1&&(r>uA||(r>uB&&vMp.x>uX)))discard; if(uMode==2&&(r<uA||(r<uB&&vMp.x>uX)))discard; if(uMode==3&&vMp.x-r*uK>uX)discard;
 if(uMode==5&&(vS<uN-.5||(vS<uN+.5&&(vMp.x-uX)*uK>0.)))discard; if(uMode==6&&r>uB)discard; if(uMode==7&&r<uB)discard; if(uMode==8)discard;
 if(uMode==9&&((vMp.x-uX)*uK<0.||(uA>0.&&r>uA)))discard; if(uMode==10&&(vS<uN-.5||(vS<uN+.5&&dot(vMp-uTip,uDir)<0.)))discard;}`;
function mats(look,back,F){
 const u={uSec:SEC,uS1:S1,uS2:S2,uMode:{value:0},uA:{value:0},uB:{value:0},uX:{value:0},uK:{value:0},uN:{value:0},uC:{value:new THREE.Vector2()},uTip:{value:V(0,0,0)},uDir:{value:V(0,0,1)},uF:{value:F||new THREE.Matrix4()}};
 const patch=m=>{m.onBeforeCompile=s=>{Object.assign(s.uniforms,u);s.vertexShader='attribute float aS;varying vec3 vMp;varying vec3 vWp;varying float vS;uniform mat4 uF;\n'+s.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nvS=aS;vMp=(uF*vec4(position,1.)).xyz;vWp=(modelMatrix*vec4(position,1.)).xyz;');
  s.fragmentShader=GL+'\n'+s.fragmentShader.replace('void main() {','void main() { hideCut();')};m.customProgramCacheKey=()=>'hc'+(m.vertexColors?1:0);return m};
 return{a:patch(new THREE.MeshStandardMaterial({color:look[0],metalness:look[1],roughness:look[2],envMapIntensity:.62})),b:patch(new THREE.MeshBasicMaterial({color:back,side:THREE.BackSide,polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-16,toneMapped:false})),u}}
const dim=c=>new THREE.Color(c).multiplyScalar(.62).getHex();
const solid=(g,m)=>{if(!g.attributes.aS)g.setAttribute('aS',new THREE.BufferAttribute(new Float32Array(g.attributes.position.count),1));const o=new THREE.Group(),f=new THREE.Mesh(g,m.a),k=new THREE.Mesh(g,m.b);f.frustumCulled=k.frustumCulled=false;o.add(f,k);o.u=m.u;o.m=m;return o};
const bbox=s=>{const g=s.children[0].geometry;if(!g.boundingBox)g.computeBoundingBox();return g.boundingBox};
const dec=(s,T)=>{const b=atob(s),n=b.length,u=new Uint8Array(n);for(let i=0;i<n;i++)u[i]=b.charCodeAt(i);return T?new T(u.buffer):u};
// unpack a mesh. Corner normals: smooth over shallow edges, sharp over steep ones
function mesh(d,Q,O,soft=.86){
 const v=dec(d.v,Int16Array),t=d.w===16?dec(d.i,Uint16Array):dec(d.i,Uint32Array),s=d.s?dec(d.s,Uint16Array):null,nt=t.length/3,nv=v.length/3;
 const fn=new Float32Array(nt*3),ar=new Float32Array(nt),st=new Uint32Array(nv+1);
 for(let i=0;i<nt;i++){const a=t[3*i]*3,b=t[3*i+1]*3,c=t[3*i+2]*3,ax=v[b]-v[a],ay=v[b+1]-v[a+1],az=v[b+2]-v[a+2],bx=v[c]-v[a],by=v[c+1]-v[a+1],bz=v[c+2]-v[a+2];const x=ay*bz-az*by,y=az*bx-ax*bz,z=ax*by-ay*bx,l=Math.hypot(x,y,z)||1;fn[3*i]=x/l;fn[3*i+1]=y/l;fn[3*i+2]=z/l;ar[i]=l;for(let k=0;k<3;k++)st[t[3*i+k]+1]++}
 for(let i=0;i<nv;i++)st[i+1]+=st[i];const at=st.slice(),adj=new Uint32Array(nt*3);for(let i=0;i<nt*3;i++)adj[at[t[i]]++]=(i/3)|0;
 const P=new Float32Array(nt*9),N=new Float32Array(nt*9),S=new Float32Array(nt*3);
 for(let i=0;i<nt;i++)for(let k=0;k<3;k++){const q=t[3*i+k],o=9*i+3*k;for(let c=0;c<3;c++)P[o+c]=v[3*q+c]/Q+O[c];if(s)S[3*i+k]=s[q];let x=0,y=0,z=0;const e=Math.min(st[q+1],st[q]+40);
  for(let j=st[q];j<e;j++){const f=adj[j];if(fn[3*f]*fn[3*i]+fn[3*f+1]*fn[3*i+1]+fn[3*f+2]*fn[3*i+2]>soft){const w=ar[f];x+=fn[3*f]*w;y+=fn[3*f+1]*w;z+=fn[3*f+2]*w}}const l=Math.hypot(x,y,z);for(let c=0;c<3;c++)N[o+c]=l>0?[x,y,z][c]/l:fn[3*i+c]}
 const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.BufferAttribute(P,3));g.setAttribute('normal',new THREE.BufferAttribute(N,3));g.setAttribute('aS',new THREE.BufferAttribute(S,1));return g}
// ---------- tools. Origin = the point the simulation tracks, so what you see is what cut. Turning tools hang from +z, round tools stand on it.
const steel=[0x9a9da1,.9,.34],carb=[0x55585c,.75,.36],gold=[0xb79a4b,.8,.36];
const tm=c=>new THREE.MeshStandardMaterial({color:c[0],metalness:c[1],roughness:c[2],side:THREE.DoubleSide});
function plate(pts,th,c,y0=0){const g=new THREE.ExtrudeGeometry(new THREE.Shape(pts.map(p=>new THREE.Vector2(p[0],p[1]))),{depth:th,bevelEnabled:false});g.rotateX(PI/2);g.translate(0,y0+th,0);return new THREE.Mesh(g,tm(c))}
function round(rf,L,c,nz=60,na=48){const P=[],I=[];for(let i=0;i<=nz;i++)for(let j=0;j<=na;j++){const z=L*i/nz,a=j/na*2*PI,r=rf(a,z);P.push(r*Math.cos(a),r*Math.sin(a),z)}
 const w=na+1;for(let i=0;i<nz;i++)for(let j=0;j<na;j++){const a=i*w+j;I.push(a,a+1,a+w,a+1,a+w+1,a+w)}const c0=P.length/3;P.push(0,0,0);for(let j=0;j<na;j++)I.push(c0,j+1,j);
 const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.Float32BufferAttribute(P,3));g.setIndex(I);g.computeVertexNormals();return new THREE.Mesh(g,tm(c))}
const flute=(a,z,n,R,lead,dep)=>{const q=((a-z/lead*2*PI)*n/(2*PI)%1+1)%1;return R*(1-dep*Math.pow(Math.sin(PI*cl(q/.6)),2))};
const twist=(d,L,pt)=>{const R=d/2,ln=pt>=180?0:R/Math.tan(pt/2*PI/180),fl=L*.8;return round((a,z)=>(ln?Math.min(1,z/ln):1)*(z<fl?flute(a,z,2,R,d*3.4,.36):R),L,carb,90,56)};
const mill=(d,L,cr,neck)=>{const R=d/2,loc=neck?neck[1]:Math.min(L*.75,d*4);return round((a,z)=>{let r=z<loc?flute(a,z,3,R,d*2.6,.28):neck?neck[0]/2:R;if(cr&&z<cr)r-=cr-Math.sqrt(Math.max(0,cr*cr-(cr-z)**2));return Math.max(r,0)},L,carb,Math.min(420,Math.max(40,Math.round(L/d*14))),96)};
const tapT=(d,p,L)=>round((a,z)=>{if(z>Math.min(L*.6,d*2.5))return d*.36;const ph=(((z-a/(2*PI)*p)/p)%1+1)%1;let r=Math.min(d/2-.54*p*Math.abs(ph*2-1),d/2-.62*p*Math.max(0,1-z/(3*p)));const f=((a*4/(2*PI))%1+1)%1;return f<.3?r*(1-.3*Math.sin(PI*f/.3)):r},L,gold,Math.min(260,Math.round(L/p*8)),64);
const cylX=(d,x0,x1,z,c)=>{const m=new THREE.Mesh(new THREE.CylinderGeometry(d/2,d/2,x1-x0,32),tm(c));m.rotation.z=PI/2;m.position.set((x0+x1)/2,0,z);return m};
function makeTool(o){
 const g=new THREE.Group(),spin=new THREE.Group();g.spin=spin;const L=(o.stick||Math.max((o.used||0)*1.25+8,(o.d||4)*5));
 if(o.shape){const inside=o.side==='id',T=inside?2:3;g.add(plate(o.shape.cut,T,gold,0));o.shape.hold.forEach((h,i)=>{const X=h.map(p=>p[0]),R=h.map(p=>p[1]),x0=Math.min(...X),x1=Math.max(...X),r0=Math.min(...R),r1=Math.max(...R);if(inside){g.add(cylX(r1-r0,x0,x1,(r0+r1)/2,steel));g.add(cylX(Math.max(r1-r0,8)*1.6,x1,x1+26,(r0+r1)/2,steel))}else g.add(plate(h,10,steel,.4))})}
 else if(o.mode==='part'){g.add(plate([[0,0],[o.w,0],[o.w,30],[0,30]],3,gold,0));g.add(plate([[0,24],[o.w+10,24],[o.w+10,60],[0,60]],10,steel,.3))}
 else if(o.mode==='knurl'){for(const s of[1,-1]){const R=Math.max(3,o.r*.5),w=new THREE.Group(),m=round((a,z)=>R-.18*Math.abs(((a*35/PI)%1+1)%1*2-1),3,gold,2,280);m.position.z=-1.5;w.add(m);const cap=new THREE.Mesh(new THREE.CircleGeometry(R*.97,40),tm(gold));cap.position.z=1.5;w.add(cap);w.rotation.y=PI/2;const f=new THREE.Group();f.add(w);f.rotation.z=s*PI/6;f.position.set(1.5,0,R);const h=new THREE.Group();h.add(f);const b=new THREE.Mesh(new THREE.BoxGeometry(5,3,26),tm(steel));b.position.set(5,0,R+13);h.add(b);const k=new THREE.Group();k.add(h);k.side=s;k.wheel=w;k.R=R;g.add(k)}}
 else{const pt=o.point||o.drill,p=o.tap||(o.mode==='tap'&&o.lead);spin.add(p?tapT(o.d,p,L):pt?twist(o.d,L,pt):mill(o.d,L,o.corner||0,o.neck));if(o.holder_d){const h=new THREE.Mesh(new THREE.CylinderGeometry(o.holder_d/2,o.holder_d/2,30,40),tm(steel));h.rotation.x=PI/2;h.position.z=L+15;spin.add(h)}g.add(spin)}
 g.traverse(m=>{if(m.isMesh)m.frustumCulled=false});return g}
// ---------- workholding
function sector(ri,ro,a0,a1,L){const s=new THREE.Shape();s.absarc(0,0,ro,a0,a1,false);for(let i=0;i<=24;i++){const a=lerp(a1,a0,i/24);s.lineTo(ri*Math.cos(a),ri*Math.sin(a))}s.closePath();const g=new THREE.ExtrudeGeometry(s,{depth:L,bevelEnabled:false,curveSegments:24});g.applyMatrix4(new THREE.Matrix4().set(0,0,-1,0,1,0,0,0,0,1,0,0,0,0,0,1));g.computeVertexNormals();return g}
function makeHold(h){
 const g=new THREE.Group(),x=h.face,b=h.r,add=(geo,c)=>{const m=solid(geo,mats(c,dim(c[0])));g.add(m);return m},lathe=pr=>{const q=new THREE.LatheGeometry(pr.map(p=>new THREE.Vector2(p[1],p[0])),64);q.rotateZ(-PI/2);return q};
 const sc=[0x6d7278,.8,.42],al=[0xa9b4bf,.55,.45],bodyc=[0x3d4044,.7,.5];
 if(h.solid){const p=h.solid.p,t=h.solid.t,q=new Float32Array(t.length*3);t.forEach((i,k)=>{for(let c=0;c<3;c++)q[3*k+c]=p[3*i+c]});const G=new THREE.BufferGeometry();G.setAttribute('position',new THREE.BufferAttribute(q,3));G.computeVertexNormals();add(G,h.kind==='vise'?sc:al)}
 if(h.kind==='arbor')add(lathe([[x-.03,0],[x-.03,b+4],[x-12,b+4],[x-16,b+9],[x-36,b+9],[x-36,0]].reverse()),al);
 if(h.kind==='collet'||h.kind==='soft'){const L=20,ro=Math.max(b+5.2,b*1.35),gap=.035;for(let i=0;i<3;i++){const m=add(sector(b+.015,ro,PI/2+i*2*PI/3+gap,PI/2+(i+1)*2*PI/3-gap,L),h.kind==='soft'?al:sc);m.position.x=x}
  add(lathe([[x-3,ro+.05],[x-3,ro+5],[x-9,ro+9],[x-30,ro+9],[x-30,ro+.05],[x-3,ro+.05]].reverse()),bodyc)}
 return g}
// ---------- state
const TABS=[['make','Make',D.parts.length],['steps','Assemble',D.steps.length],['apart','Take apart',D.apart.length||D.steps.length],['find','Findings',D.find.length+D.tests.length]].filter(a=>a[2]);
let tab=(TABS[0]||['make'])[0],part=D.parts.length?D.parts[0].key:'',step=0,t=0,playing=!calm,speed=1,steps=[],busy=0,W=null;const cache={};
const on=i=>$(i).getAttribute('aria-pressed')==='true',PT=()=>D.parts.find(p=>p.key===part);
async function load(k){if(cache[k])return cache[k];$('load').hidden=false;$('load').textContent='Loading';const s=await new Response(new Blob([dec($('d-'+k).textContent)]).stream().pipeThrough(new DecompressionStream('gzip'))).text();return cache[k]=JSON.parse(s)}
const wipe=()=>{while(world.children.length)world.remove(world.children[0]);$('tagT').hidden=$('tagH').hidden=$('scale').hidden=true;W=null};
const spindle=h=>h.kind==='collet'||h.kind==='soft'||h.kind==='arbor';
// ---------- machining
function build(j){
 if(j.built)return j.built;const c=LOOK[PT().look],back=dim(c[0]),B={V:[],R:[],c,back};B.F=j.holds.map(h=>new THREE.Matrix4().set(...h.R[0],0,...h.R[1],0,...h.R[2],0,0,0,0,1));
 B.final=solid(mesh(j.final,j.Q,j.o),mats(c,back));B.bb=j.holds.map((h,i)=>bbox(B.final).clone().applyMatrix4(B.F[i]));
 j.ops.forEach((o,i)=>{const F=B.F[o.hold];if(o.m){const s=B.V[i]=solid(mesh(o.m,j.Q,j.o),mats(c,back,F));o.bb=bbox(s).clone().applyMatrix4(F)}else o.bb=B.bb[o.hold];if(o.rest)B.R[i]=solid(mesh(o.rest,j.Q,j.o),mats(c,back))});return j.built=B}
function devMesh(j){if(j.devm)return j.devm;const d=j.dev,g=mesh(d,j.Q,j.o,.8),E=dec(d.d,Int8Array),C=dec(d.c,Uint8Array),q=d.w===16?dec(d.i,Uint16Array):dec(d.i,Uint32Array),c=new Float32Array(q.length*3),A=new THREE.Color(),mix=(a,b,k)=>A.setHex(a).lerp(new THREE.Color(b),k);
 for(let i=0;i<q.length;i++){const e=C[q[i]]?0:E[q[i]]/200,k=cl((Math.abs(e)-.03)/.17);if(k<=0)A.setHex(0xb9bab8);else e>0?mix(0xf0a583,0xcf3410,k):mix(0x7ea2ea,0x1f55d6,k);A.convertSRGBToLinear();c[3*i]=A.r;c[3*i+1]=A.g;c[3*i+2]=A.b}
 g.setAttribute('color',new THREE.BufferAttribute(c,3));const m=mats([0xffffff,0,.62],0x74777a);m.a.vertexColors=true;return j.devm=solid(g,m)}
const rmax=b=>Math.max(b.max.z,b.max.y,-b.min.z,-b.min.y),plunge=o=>o.path[o.path.length-1][0]-o.path[0][0]<.3;
// the surface a roughing pass leaves, so a half-finished cut looks solid
function shells(o){if(o.mode!=='turn'||!o.rough.length||plunge(o))return[];const od=o.side==='od',R=rmax(o.bb);return o.rough.slice().sort((a,b)=>od?b-a:a-b).map(l=>{const g=new THREE.LatheGeometry(o.path.map(a=>new THREE.Vector2(od?Math.max(l,a[1]):Math.max(0,Math.min(l,a[1])),a[0])),72);g.rotateZ(-PI/2);const n=g.index.array;if(od)for(let i=0;i<n.length;i+=3){const q=n[i];n[i]=n[i+1];n[i+1]=q}g.computeVertexNormals();const m=solid(g,mats([CUTC,.1,.5],CUTB));m.u.uMode.value=9;m.u.uA.value=od?R:0;return m})}
function showOp(j,st){
 const B=build(j),k=st.k,h=j.holds[st.h],g=new THREE.Group(),work=new THREE.Group(),fr=new THREE.Group();fr.applyMatrix4(B.F[st.h]);work.add(fr);g.add(work);world.add(g);const add=o=>{o.u.uMode.value=0;fr.add(o);return o},o=j.ops[k];
 W={j,st,h,work,B,g,o,sp:spindle(h),kind:'cut'};SEC.value=0;
 if(st.kind==='check'){const d=devMesh(j),c=bbox(d).getCenter(V(0,0,0));add(d);if(!W.sp){work.position.copy(c).negate();work.position.z=0;const p=new THREE.Group();g.add(p);p.add(work);W.piv=p}W.dev=d;$('scale').hidden=false;const q=j.stat;$('stat').textContent=`${(q.within*100).toFixed(1)}% of the surface is within 0.025. Most left on ${q.left.toFixed(2)}, most too deep ${q.deep.toFixed(2)}.`+(q.skipped>0?` ${Math.round(q.skipped*100)}% is thread or knurl the CAD draws plain, and is left out.`:'')+(q.fails.length?' Did not pass its check.':'')+(q.asks||[]).map(a=>a.ok===null?` Waiting for a person to decide: ${a.text}.`:a.ok?` ${a.who} accepted: ${a.text} (${a.why}).`:'').join('');return}
 add(B.final);j.ops.forEach((p,i)=>{const v=B.V[i];if(!v||i<k)return;const hot=i===k&&st.kind==='op';v.m.a.color.setHex(hot?CUTC:B.c[0]);v.m.a.metalness=hot?.1:B.c[1];v.m.b.color.setHex(hot?CUTB:B.back);add(v)});
 B.R.forEach((r,i)=>{if(i>=k){r.position.set(0,0,0);add(r);if(i===k&&st.kind==='op')W.rest=r}});
 W.hold=makeHold(h);W.hold.visible=on('hold');g.add(W.hold);
 if(st.kind==='op'){W.sh=shells(o);W.sh.forEach(m=>work.add(m));W.tool=makeTool(o);g.add(W.tool);
  const hole=o.drill||o.tap;if(W.sp){slice([0,-1,0],0,[0,0,1],0);W.can=1}else if(hole){const d=dir(st),p=o.path[0];slice([d.x,d.y,0],d.x*p[0]+d.y*p[1]);W.can=1}}
 else if(W.sp){slice([0,-1,0],0,[0,0,1],0);W.can=1}
 $('tagH').hidden=!on('hold');$('tagH').textContent='Example: '+h.title.charAt(0).toLowerCase()+h.title.slice(1)}
function pathAt(p,x){if(x<=p[0][0])return p[0][1];for(let i=1;i<p.length;i++)if(x<=p[i][0]){const a=p[i-1],b=p[i];return b[0]===a[0]?b[1]:lerp(a[1],b[1],(x-a[0])/(b[0]-a[0]))}return p[p.length-1][1]}
let clock=0;
function drawOp(dt){
 const{j,st,work,o,B,sp}=W,wr=work.rotation;
 if(st.kind==='check'){if(!calm){if(sp)wr.x+=dt*.35;else W.piv.rotation.z+=dt*.35}return}
 if(st.kind==='load'){const e=ease(cl(t*1.5)),b=B.bb[st.h],q=(b.max.x-b.min.x)*.7;if(sp)work.position.x=lerp(q,0,e);else work.position.z=lerp((b.max.z-b.min.z)*1.1,0,e);return}
 const T=W.tool,u=B.V[st.k]?B.V[st.k].u:{uMode:{},uA:{},uB:{},uX:{},uK:{},uN:{},uC:{value:new THREE.Vector2()},uTip:{value:V(0,0,0)},uDir:{value:V(0,0,0)}},m=o.mode,bb=o.bb,spin=playing?dt*2*PI*1.4*speed:0,q=cl((t-.06)/.86);let out=t<.06?1-t/.06:t>.92?(t-.92)/.08:0;clock+=dt*(playing?speed:0);out=ease(out);
 const R=rmax(bb),up=(x,r)=>T.position.set(x,0,r);u.uMode.value=0;
 if(m==='turn'){const p=o.path,x0=p[0][0],x1=p[p.length-1][0],od=o.side==='od';
  if(plunge(o)){const r1=p.reduce((a,b)=>od?Math.min(a,b[1]):Math.max(a,b[1]),p[0][1]),r=od?lerp(R+.4,r1,q):lerp(Math.max(0,r1-2),r1,q);up((x0+x1)/2+(od?0:out*18),r+(od?out*5:-out*.4));u.uMode.value=od?6:7;u.uB.value=r}
  else{const ap=o.rough.slice().sort((a,b)=>od?b-a:a-b),n=ap.length+1,w=ap.map(()=>.6).concat([1.4]),tot=w.reduce((a,b)=>a+b);let a=q*tot,i=0;while(i<n-1&&a>w[i]){a-=w[i];i++}const f=cl(a/w[i]*1.08),lim=i<n-1?ap[i]:(od?0:1e5),x=lerp(x1,x0,f),r0=pathAt(p,x),r=od?Math.max(lim,r0):Math.min(lim,r0),lift=f>=1&&i<n-1?.6:0;
   up(x+(od?0:out*18),r+(od?out*5+lift:-out*.4-lift));u.uMode.value=od?1:2;u.uA.value=i?ap[i-1]:(od?1e5:0);u.uB.value=i<n-1?lim:od?0:1e5;u.uX.value=x;W.sh.forEach((s,k)=>{s.visible=k===i||k===i-1;s.u.uX.value=x;s.u.uK.value=k===i?1:-1})}
  wr.x+=spin}
 else if(m==='drill'||m==='tap'){const at=o.at||[0,0],ln=m==='tap'||o.point>=180?0:o.d/2/Math.tan(o.point/2*PI/180),x=lerp(bb.max.x+1.5,o.x_end-ln,q)+out*14;T.position.set(x,at[0],at[1]);T.rotation.set(0,PI/2,0);u.uMode.value=3;u.uX.value=x;u.uK.value=ln?1/Math.tan(o.point/2*PI/180):0;u.uC.value.set(at[0],at[1]);if(at[0]||at[1]){T.spin.rotation.z=clock*24;wr.x=0}else if(m==='tap')wr.x=-x/o.lead*2*PI;else wr.x+=spin}
 else if(m==='knurl'){const x=lerp(o.xs[0],o.xs[1],q);u.uMode.value=5;u.uN.value=0;u.uX.value=x;u.uK.value=Math.sign(o.xs[0]-o.xs[1]);T.position.set(x,0,0);T.children.forEach(c=>{if(!c.side)return;c.rotation.x=c.side*.95;c.children[0].position.z=o.r-.26+out*5;c.wheel.rotation.x+=spin*o.r/c.R});wr.x+=spin}
 else if(m==='part'){const r=lerp(R+.3,-.15,cl(q*1.15)),a=ease(cl((q-.87)/.13)),away=R*.6;up(o.x0,r+out*4);u.uMode.value=6;u.uB.value=r;if(W.rest){const d=V(-a*away,0,0).applyMatrix4(B.F[st.h].clone().invert());W.rest.position.copy(d)}W.hold.position.x=-a*away;if(a<=0)wr.x+=spin}
 else if(m==='thread'){const n=o.starts,a=Math.min(n-1,Math.floor(q*n)),f=cl((q*n-a)*1.06),x=lerp(o.xs[0],o.xs[1],f);u.uMode.value=5;u.uN.value=a;u.uX.value=x;u.uK.value=Math.sign(o.xs[0]-o.xs[1]);const s=o.side==='id'?-1:1;up(x+(s<0?out*18:0),o.root+s*((f>=1&&a<n-1?.8:0)+out*(s<0?.5:4)));wr.x=PI/2-(o.phase*PI/180+(x-o.xs[0])/o.lead*2*PI*(o.right?1:-1))-a*2*PI/n}
 else if(m==='mill'){const p=o.path;if(!W.len){W.len=[0];for(let i=1;i<p.length;i++)W.len.push(W.len[i-1]+Math.hypot(p[i][0]-p[i-1][0],p[i][1]-p[i-1][1],p[i][2]-p[i-1][2])+.2)}const L=W.len,s=q*L[L.length-1];let i=0;while(i<p.length-2&&s>L[i+1])i++;const f=cl((s-L[i])/(L[i+1]-L[i])),A=p[i],C=p[i+1],P=V(...[0,1,2].map(c=>lerp(A[c],C[c],f))),X=V(...[3,4,5].map(c=>lerp(A[c],C[c],f))).normalize();
  u.uMode.value=q>=1?8:10;u.uN.value=i;u.uTip.value.copy(P);u.uDir.value.set(C[0]-A[0],C[1]-A[1],C[2]-A[2]).normalize();
  if(sp){const a=Math.atan2(X.y,X.z);wr.x=Math.hypot(X.y,X.z)>.01?a:0;const e=new THREE.Euler(wr.x,0,0);P.applyEuler(e);X.applyEuler(e)}
  T.position.copy(P).addScaledVector(X,out*Math.max(8,(o.d||4)*1.5));T.quaternion.setFromUnitVectors(V(0,0,1),X);T.spin.rotation.z=o.tap?-(o.path[0][2]-lerp(A[2],C[2],f))/o.tap*2*PI:clock*22}
 if(q>=1){u.uMode.value=8;if(W.sh)W.sh.forEach(s=>s.visible=false)}W.hold.rotation.x=sp?wr.x:0}
// ---------- assembly
const val=(q,k,d)=>q[k]===undefined?d:q[k];
function poseAt(K,u){let i=0;while(i<K.length-2&&u>K[i+1][0])i++;const a=K[i],b=K[Math.min(i+1,K.length-1)],f=cl((u-a[0])/((b[0]-a[0])||1)),ax=(K.find(k=>k[1].axis)||[0,{axis:'x'}])[1].axis,ab=(K.find(k=>k[1].about)||[0,{about:[0,0,0]}])[1].about;return{move:a[1].move.map((m,c)=>lerp(m,b[1].move[c],f)),turn:lerp(a[1].turn,b[1].turn,f)*PI/180,axis:ax,about:ab}}
function place(o,q){const r=new THREE.Matrix4()['makeRotation'+q.axis.toUpperCase()](q.turn),a=V(...q.about);o.matrixAutoUpdate=false;o.matrix.makeTranslation(...a.clone().add(V(...q.move)).toArray()).multiply(r).multiply(new THREE.Matrix4().makeTranslation(-a.x,-a.y,-a.z));o.matrixWorldNeedsUpdate=true}
function showAsm(j,st){
 if(!j.built){j.built={};Object.keys(j).filter(k=>k!=='built').forEach((k,i)=>{const L=LOOK[j[k].look];j.built[k]=solid(mesh(j[k],j[k].Q,j[k].o),mats(L,D.cut?SLICE[i%SLICE.length]:dim(L[0])))})}
 const s=st.s,M=j.built;W={kind:'asm',st,M,mov:Object.keys(s.moves),box:new THREE.Box3()};
 for(const k of[...s.show,...W.mov]){const p=M[k];place(p,{move:[0,0,0],turn:0,axis:'x',about:[0,0,0]});p.u.uMode.value=0;world.add(p);for(const u of W.mov.includes(k)?[0,.33,.66,1]:[1]){if(W.mov.includes(k))place(p,poseAt(s.moves[k],u));W.box.union(bbox(p).clone().applyMatrix4(p.matrix))}}
 if(D.cut&&s.cut){const n=[[1,0,0],[0,-1,0],[0,0,1]][D.cut[0]];slice(n,D.cut[1]*n[D.cut[0]]);W.can=1}
 $('tagT').textContent=W.mov[0].charAt(0).toUpperCase()+W.mov[0].slice(1)+(W.mov.length>1?` and ${W.mov.length-1} more`:'');$('tagT').hidden=false}
function drawAsm(){const u0=cl((t-.06)/.86),u=W.st.back?1-u0:u0;for(const k of W.mov)place(W.M[k],poseAt(W.st.s.moves[k],u))}
// ---------- steps
const secs=o=>o.mode==='turn'?(plunge(o)?3.2:3.4+1.5*o.rough.length):o.mode==='thread'?(o.starts>1?8:5):o.mode==='mill'?(o.drill||o.tap?4:Math.min(16,4+o.path.length*.35)):o.mode==='part'?3.4:o.mode==='knurl'?5:3.6;
function build_steps(){
 if(tab==='make'){const p=PT();if(p.pics)return p.pics.map(q=>({kind:'pic',name:q.name,tool:q.tool,hold:q.hold,note:q.note,img:q.img,dur:5}));const j=cache[part],o=[];if(!j)return[];
  j.holds.forEach((h,i)=>{const k=j.ops.findIndex(q=>q.hold===i);o.push({kind:'load',h:i,k:k<0?j.ops.length:k,name:h.title,note:h.note,dur:2.4});j.ops.forEach((q,k)=>{if(q.hold===i)o.push({kind:'op',h:i,k,name:q.name,tool:q.text,hold:h.title,note:q.note,op:q,dur:secs(q)})})});
  o.push({kind:'check',h:0,k:0,name:'Compare with the CAD',dur:9});return o}
 if(tab==='find')return D.find.map(f=>({kind:'pic',name:f.t,note:f.note,img:f.img,dur:5}));
 const own=tab==='apart'&&D.apart.length,L=tab==='steps'?D.steps:own?D.apart:D.steps.slice().reverse();return L.map(s=>({kind:'asm',s,back:tab==='apart'&&!own,name:tab==='apart'&&!own?'Undo: '+s.name.charAt(0).toLowerCase()+s.name.slice(1):s.name,tool:s.tool,note:s.note,dur:s.dur}))}
const esc=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/"/g,'&quot;');
function side(){let h='',ph=-1;
 if(tab==='make')h+=(D.parts.length>1?`<select id="pick" aria-label="Part">${D.parts.map(p=>`<option value="${esc(p.key)}"${p.key===part?' selected':''}>${esc(p.name)}</option>`).join('')}</select>`:`<h2>${esc(PT().name)}</h2>`)+(PT().note?`<p>${esc(PT().note)}</p>`:'');
 else h+=`<h2>${{steps:'Putting it together',apart:'Taking it apart',find:'What the checks changed'}[tab]}</h2>`+(tab==='steps'&&D.asmnote?`<p>${esc(D.asmnote)}</p>`:'');
 h+='<ol>';const many=steps.some(s=>s.h>0);steps.forEach((s,i)=>{if(many&&s.kind!=='check'&&s.h!==ph){ph=s.h;h+=`</ol><h3>Hold ${ph+1}</h3><ol>`}
  h+=`<li><button data-i="${i}"${i===step?' aria-current="step"':''}><span>${i+1}</span>${esc(s.name)}</button>`;
  if(i===step){const o=s.op||{},row=(a,b)=>b?`<dt>${a}</dt><dd>${esc(b)}</dd>`:'',d=(s.note?`<p>${esc(s.note)}</p>`:'')+'<dl>'+row(tab==='make'?'Tool':'With',s.tool)+row('Held by',s.hold&&s.kind==='op'?s.hold+' (example)':s.hold)+(o.used&&o.d?row('Depth',`${o.used.toFixed(1)} mm, ${(o.used/o.d).toFixed(1)} × diameter`+(o.reach?`, tool reaches ${o.reach}`:'')):'')+(o.stick?row('Sticks out',`${o.stick} mm`):'')+'</dl>';if(!/<dl><\/dl>$/.test(d)||s.note)h+=`<div class="det">${d}</div>`}h+='</li>'});h+='</ol>';
 if(tab==='find')h+=(D.tests.length?`<h3>Still to test on the bench</h3><ol>${D.tests.map(q=>`<li class="plain">${esc(q)}</li>`).join('')}</ol>`:'')+`<h3>Not simulated</h3><p>${esc(D.limits)}</p>`+(D.src.length?`<h3>Sources</h3><p>${D.src.map(a=>/^https?:/.test(a[1])?`<a href="${esc(a[1])}" target="_blank" rel="noopener">${esc(a[0])}</a>`:esc(a[0])).join('<br>')}</p>`:'');
 $('side').innerHTML=h}
// ---------- camera
let goal=null;
function dir(st){if(st.kind==='asm')return(D.cut&&st.s.cut?[V(1,-.4,.5),V(-.28,-1,.45),V(-.3,-.6,1.2)][D.cut[0]]:V(-.5,-1,.62)).normalize();const l=W.h.look;if(st.kind!=='check'&&l)return V(l[0]*.9-l[1]*.35,l[1]*.9+l[0]*.35,.75).normalize();return V(-.28,-1,.62).normalize()}
function frame(st,now){if(!W)return;const c=V(0,0,0),d=dir(st),asp=ren.domElement.clientWidth/ren.domElement.clientHeight,h=2*Math.tan(cam.fov/2*PI/180);let w;
 if(st.kind==='asm'||(!W.sp&&st.kind!=='check')||st.kind==='check'){let b;if(st.kind==='asm')b=W.box;else if(st.kind==='check'){b=bbox(W.dev).clone();if(W.piv){const m=b.getCenter(V(0,0,0));b.translate(V(-m.x,-m.y,0))}}else{b=W.B.bb[st.h].clone().union(W.o.bb)}b.getCenter(c);const s=b.getSize(V(0,0,0)),r=s.length()/2;
  const X=V(0,0,1).cross(d).normalize(),Y=d.clone().cross(X),ex=v=>Math.abs(v.x)*s.x+Math.abs(v.y)*s.y+Math.abs(v.z)*s.z,pad=st.kind==='op'?1.75:st.kind==='load'?1.6:1.35;if(st.kind==='op')c.z+=s.z*.2;w=Math.max(ex(X)*pad/asp,ex(Y)*pad)*asp;goal={c,p:c.clone().addScaledVector(d,w/(h*asp)+r*.5)}}
 else{const o=W.o,b=st.kind==='load'?W.B.bb[st.h].clone().union(o.bb):o.bb,L=b.max.x-b.min.x,R=rmax(b),x0=W.h.face;if(st.kind==='load'){c.x=(b.max.x+x0-10)/2;w=b.max.x-x0+Math.max(20,R*3)}else{c.x=(b.min.x+b.max.x)/2;c.z=R*.35;w=Math.max(L*1.75,R*5.4,12)}goal={c,p:c.clone().addScaledVector(d,Math.max(w/(h*asp),w*.42/h)*1.04)}}
 if(now||calm){cam.position.copy(goal.p);ctl.target.copy(goal.c);goal=null}}
ctl.addEventListener('start',()=>goal=null);
function tags(){const w=ren.domElement.clientWidth,h=ren.domElement.clientHeight,top=$('cap').offsetHeight+20,put=(el,p)=>{const q=p.project(cam),x=(q.x+1)/2*w,y=(1-q.y)/2*h;el.style.transform=`translate(${cl(x,6,w-el.offsetWidth-6)}px,${cl(y,top,h-el.offsetHeight-6)}px)`};if(!W)return;
 if(!$('tagT').hidden){if(W.tool){const T=W.tool;put($('tagT'),T.position.clone().add(T.spin.children.length?V((W.o.d||4)*.7,0,(W.o.d||4)*1.2):V(4,0,9)))}else if(W.kind==='asm'){const p=W.M[W.mov[0]],b=bbox(p);p.updateMatrixWorld(true);put($('tagT'),V(b.max.x,(b.min.y+b.max.y)/2,b.max.z).applyMatrix4(p.matrixWorld))}}
 if(!$('tagH').hidden&&W.hold){if(W.sp)put($('tagH'),V(W.h.face-9,-6,-8));else{if(!W.hc)W.hc=new THREE.Box3().setFromObject(W.hold);const b=W.hc,l=W.h.look||[0,-1];put($('tagH'),V(l[0]?l[0]*b.max.x:b.min.x,l[1]<0?b.min.y:b.max.y*.6,b.min.z+2))}}}
// ---------- running it
async function go(i,o={}){const my=++busy;try{
 if(tab==='make'&&!PT().pics)await load(part);if(tab==='steps'||tab==='apart')await load('asm');if(my!==busy)return;$('load').hidden=true;
 steps=build_steps();step=cl(i,0,Math.max(0,steps.length-1));t=o.t||0;const s=steps[step]||{kind:'none',name:'Still to test'};wipe();const pic=s.kind==='pic';$('pic').hidden=!pic;
 if(pic){$('pic').src=s.img;$('pic').alt=s.name}else if(s.kind==='asm')showAsm(cache.asm,s);else if(s.kind!=='none')showOp(cache[part],s);
 for(const k of['hold','fit'])$(k).disabled=!W||(k==='hold'&&W.kind==='asm');$('cut').disabled=!W||!W.can;SEC.value=W&&W.can&&on('cut')?1:0;
 if(W&&W.tool&&s.tool){$('tagT').textContent=s.tool;$('tagT').hidden=false}
 $('t1').textContent=s.name;$('t2').textContent=steps.length?`${tab==='make'?PT().name:TABS.find(a=>a[0]===tab)[1]}, step ${step+1} of ${steps.length}`:'';
 side();frame(s,o.instant);if(innerWidth>820){const a=$('side').querySelector('.det,[aria-current]');if(a)a.scrollIntoView({block:'nearest'})}
 try{history.replaceState(null,'','#'+(tab==='make'?part:tab)+'~'+(step+1))}catch(e){}document.body.dataset.ready=tab+part+step}catch(e){$('load').hidden=false;$('load').textContent='The 3D data didn’t load. Reload the page to try again.';console.error(e)}}
const ui=()=>{document.querySelectorAll('#tabs button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.t===tab));document.querySelectorAll('#speed button').forEach(b=>b.setAttribute('aria-pressed',+b.dataset.v===speed));$('play').textContent=playing?'Pause':'Play'};
$('ver').textContent=D.sub;$('tabs').innerHTML=TABS.map(a=>`<button data-t="${a[0]}">${a[1]}</button>`).join('');
$('tabs').onclick=e=>{const b=e.target.closest('button');if(!b)return;tab=b.dataset.t;$('side').scrollTop=0;playing=!calm;ui();go(0,{instant:1})};
$('side').onclick=e=>{const b=e.target.closest('button');if(b&&b.dataset.i)go(+b.dataset.i)};
$('side').onchange=e=>{if(e.target.id==='pick'){part=e.target.value;go(0,{instant:1}).then(()=>{const p=$('pick');if(p)p.focus()})}};
$('next').onclick=()=>{if(step<steps.length-1)return go(step+1);if(tab==='make')part=D.parts[(D.parts.indexOf(PT())+1)%D.parts.length].key;go(0,{instant:1})};$('prev').onclick=()=>go(t>.15&&t<1?step:step-1);
$('play').onclick=()=>{playing=!playing;if(playing&&t>=1)t=0;ui()};$('scrub').oninput=e=>{t=+e.target.value;playing=false;ui()};
$('speed').onclick=e=>{const b=e.target.closest('button');if(b){speed=+b.dataset.v;ui()}};
const tog=(id,f)=>$(id).onclick=()=>{$(id).setAttribute('aria-pressed',!on(id));f()};
tog('cut',()=>{SEC.value=W&&W.can&&on('cut')?1:0});tog('hold',()=>{if(W&&W.hold){W.hold.visible=on('hold');$('tagH').hidden=!on('hold')}});
$('fit').onclick=()=>steps[step]&&frame(steps[step]);
addEventListener('keydown',e=>{if(/INPUT|SELECT|BUTTON/.test(e.target.tagName))return;if(e.key===' '){e.preventDefault();$('play').click()}else if(e.key==='ArrowRight')$('next').click();else if(e.key==='ArrowLeft')$('prev').click()});
const size=()=>{const b=$('view').getBoundingClientRect();if(!b.width||!b.height)return;ren.setPixelRatio(Math.min(devicePixelRatio,2));ren.setSize(b.width,b.height,false);cam.aspect=b.width/b.height;cam.updateProjectionMatrix()};new ResizeObserver(()=>{size();if(steps[step]&&W)frame(steps[step],true)}).observe($('view'));size();
let last=0;function tick(now){requestAnimationFrame(tick);const dt=Math.min(.05,(now-last)/1000);last=now;const s=steps[step];
 if(playing&&s&&$('load').hidden){t+=dt*speed/s.dur;if(t>=1){t=1;if(step<steps.length-1)go(step+1);else{playing=false;ui()}}}
 $('scrub').value=t;if(W)W.kind==='asm'?drawAsm():drawOp(dt);if(goal){const k=1-Math.pow(.002,dt);cam.position.lerp(goal.p,k);ctl.target.lerp(goal.c,k);if(cam.position.distanceTo(goal.p)<.05)goal=null}ctl.update();ren.render(scene,cam);tags()}
const h=/^#(.+)~(\d+)$/.exec(decodeURIComponent(location.hash));if(h){if(TABS.some(a=>a[0]===h[1]))tab=h[1];else if(D.parts.some(p=>p.key===h[1])){tab='make';part=h[1]}}
ui();window.__seek=x=>{t=x;playing=false;ui()};window.__walk=()=>[...D.parts.map(p=>p.key),...TABS.slice(D.parts.length?1:0).map(a=>a[0])];go(h?+h[2]-1:0,{instant:1});requestAnimationFrame(tick);
}
