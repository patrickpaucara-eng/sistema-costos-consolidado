<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mapa visual · Sistema de costos (MN 01)</title>
<style>
:root{--ok:#2f9e6a;--warn:#e39b12;--bad:#d6453d;--na:#c3c8cf;--libro:#3b7dd8;--calc:#2f9e6a;--decision:#7a5bd1;--repite:#d6453d;--supuesto:#e39b12;--tecnico:#8a8f98}
body{margin:0;background:#f7f6f2;color:#1d2433;font:14px/1.3 "Segoe UI",system-ui,sans-serif}
.w{max-width:1200px;margin:0 auto;padding:14px}h1{font-size:20px;margin:2px 0 10px}h2{font-size:15px;margin:22px 0 6px;color:#5b6474;letter-spacing:.5px}
svg{width:100%;height:auto;display:block}svg text{font-family:"Segoe UI",system-ui,sans-serif}
.nodo{cursor:pointer}.nodo:hover rect.b,.nodo.sel rect.b{stroke:#1d2433;stroke-width:2.5}
.ley{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12px;color:#5b6474;margin:4px 0}.ley i{display:inline-block;width:11px;height:11px;border-radius:50%;margin-right:4px;vertical-align:-1px}

.t,.ts,.th{fill:#1d2433}.ts{font-size:12px;fill:#5b6474}.t,.th{font-size:14px}.th{font-weight:600}
.box{fill:#eef1f5;stroke:#8a8f98}.arr{stroke:#5b6474;stroke-width:1.5;fill:none}
.c-teal>rect,rect.c-teal{fill:#e1f5ee;stroke:#0f6e56}.c-teal>.th{fill:#085041}.c-teal>.ts{fill:#0f6e56}
.c-red>rect,rect.c-red{fill:#fcebeb;stroke:#a32d2d}.c-red>.th{fill:#791f1f}.c-red>.ts{fill:#a32d2d}
.c-purple>rect{fill:#eeedfe;stroke:#534ab7}.c-purple>.th{fill:#3c3489}.c-purple>.ts{fill:#534ab7}
.c-gray>rect{fill:#f1efe8;stroke:#5f5e5a}.c-gray>.th{fill:#444441}.c-gray>.ts{fill:#5f5e5a}
.dos{display:grid;grid-template-columns:1fr 1fr;gap:14px}.dos svg{background:#fff;border-radius:12px}
</style></head><body><div class="w">
<h1>Sistema de costos · mapa visual (MN 01)</h1>
<svg viewBox="0 0 1200 150" aria-label="Recorrido">
<defs><marker id="a" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0L10,5L0,10z" fill="#8d95a3"/></marker></defs>
<g id="pipe"></g></svg>
<div class="ley"><b>Toca un módulo ↓</b><span><i style="background:var(--ok)"></i>bien</span><span><i style="background:var(--warn)"></i>mejorable</span><span><i style="background:var(--bad)"></i>falla</span><span><i style="background:var(--na)"></i>no aplica</span><span>· 5 puntos = datos propios · Oria · práctico · decide rápido · formato</span></div>
<svg id="mapa" viewBox="0 0 1200 470" aria-label="Destinos y módulos"></svg>
<svg id="det" viewBox="0 0 1200 350" aria-label="Detalle del módulo"></svg>
<div class="ley"><b>Origen del dato:</b><span><i style="background:var(--libro)"></i>libro</span><span><i style="background:var(--calc)"></i>calculado</span><span><i style="background:var(--decision)"></i>lo decides tú</span><span><i style="background:var(--repite)"></i>lo pide pero ya lo tiene</span><span><i style="background:var(--supuesto)"></i>supuesto</span><span><i style="background:var(--tecnico)"></i>técnico</span></div>
<h2>EL REPARTO (ORIA)</h2>
<svg viewBox="0 0 1200 250" aria-label="Etapas del reparto"><g id="rep"></g></svg>
<h2>COTIZAR: ESCENARIOS DE CAPACIDAD (C44, PLANTEADO)</h2>
<div style="background:#fff;border-radius:12px;max-width:760px"><svg viewBox="0 0 680 440" role="img"><title>Escenarios de cotización y estado del sistema</title><defs><marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M2 1L8 5L2 9" fill="none" stroke="context-stroke" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></marker></defs>
<rect class="box" x="240" y="30" width="200" height="44" rx="8" stroke-width="0.5"/><text class="th" x="340" y="52" text-anchor="middle" dominant-baseline="central">Pedido del cliente</text>
<line x1="340" y1="74" x2="340" y2="98" class="arr" marker-end="url(#arrow)"/>
<rect class="box" x="210" y="100" width="260" height="44" rx="8" stroke-width="0.5"/><text class="th" x="340" y="122" text-anchor="middle" dominant-baseline="central">¿La actividad tiene ocio?</text>
<path d="M300 144 L300 162 L189 162 L189 182" fill="none" stroke="#5F5E5A" stroke-width="0.5"/><path d="M380 144 L380 162 L487 162 L487 182" fill="none" stroke="#5F5E5A" stroke-width="0.5"/>
<line x1="114" y1="182" x2="264" y2="182" stroke="#5F5E5A" stroke-width="0.5"/><line x1="409" y1="182" x2="564" y2="182" stroke="#5F5E5A" stroke-width="0.5"/>
<line x1="114" y1="182" x2="114" y2="226" class="arr" marker-end="url(#arrow)"/><line x1="264" y1="182" x2="264" y2="226" class="arr" marker-end="url(#arrow)"/><line x1="409" y1="182" x2="409" y2="226" class="arr" marker-end="url(#arrow)"/><line x1="564" y1="182" x2="564" y2="226" class="arr" marker-end="url(#arrow)"/>
<text class="ts" x="189" y="204" text-anchor="middle">Sí: hay ocio</text><text class="ts" x="487" y="204" text-anchor="middle">No: planta llena</text>
<g class="c-teal"><rect x="47" y="228" width="135" height="76" rx="8" stroke-width="0.5"/><text class="th" x="114" y="248" text-anchor="middle" dominant-baseline="central">Pedido único</text><text class="ts" x="114" y="268" text-anchor="middle" dominant-baseline="central">Piso: variable</text><text class="ts" x="114" y="288" text-anchor="middle" dominant-baseline="central">Existe en Decidir</text></g>
<g class="c-teal"><rect x="197" y="228" width="135" height="76" rx="8" stroke-width="0.5"/><text class="th" x="264" y="248" text-anchor="middle" dominant-baseline="central">Recurrente</text><text class="ts" x="264" y="268" text-anchor="middle" dominant-baseline="central">Costo ABC total</text><text class="ts" x="264" y="288" text-anchor="middle" dominant-baseline="central">Es el Cotizador</text></g>
<g class="c-teal"><rect x="342" y="228" width="135" height="76" rx="8" stroke-width="0.5"/><text class="th" x="409" y="248" text-anchor="middle" dominant-baseline="central">Desplazar</text><text class="ts" x="409" y="268" text-anchor="middle" dominant-baseline="central">+ margen perdido</text><text class="ts" x="409" y="288" text-anchor="middle" dominant-baseline="central">Existe en Decidir</text></g>
<g class="c-red"><rect x="497" y="228" width="135" height="76" rx="8" stroke-width="0.5"/><text class="th" x="564" y="248" text-anchor="middle" dominant-baseline="central">Horas extra</text><text class="ts" x="564" y="268" text-anchor="middle" dominant-baseline="central">+ recargo legal</text><text class="ts" x="564" y="288" text-anchor="middle" dominant-baseline="central">Falta (R35)</text></g>
<rect class="box" x="47" y="330" width="585" height="44" rx="8" stroke-width="0.5"/><text class="t" x="340" y="352" text-anchor="middle" dominant-baseline="central">Hoy Cotizador y Decidir no se hablan: el cotizador no elige escenario</text>
<rect class="c-teal" x="47" y="398" width="14" height="14" rx="3" stroke-width="0.5"/><text class="ts" x="68" y="409">Ya existe</text><rect class="c-red" x="150" y="398" width="14" height="14" rx="3" stroke-width="0.5"/><text class="ts" x="171" y="409">Falta</text></svg>
</div>
<h2>CONFIANZA DEL ABC Y COTIZAR FRENTE A PRESUPUESTAR (C43 · A→B)</h2>
<div class="dos"><div><svg viewBox="0 0 680 430" role="img"><title>Escalera de evidencia del costo ABC</title><defs><marker id="arrow2" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M2 1L8 5L2 9" fill="none" stroke="context-stroke" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></marker></defs>
<g class="c-gray"><rect x="60" y="210" width="180" height="80" rx="6" stroke-width="0.5"/><text class="th" x="150" y="232" text-anchor="middle" dominant-baseline="central">Mes 1</text><text class="ts" x="150" y="252" text-anchor="middle" dominant-baseline="central">Causa por juicio</text><text class="ts" x="150" y="270" text-anchor="middle" dominant-baseline="central">Costo cuadra (oráculo)</text></g>
<g class="c-purple"><rect x="250" y="150" width="180" height="140" rx="6" stroke-width="0.5"/><text class="th" x="340" y="172" text-anchor="middle" dominant-baseline="central">6+ meses</text><text class="ts" x="340" y="192" text-anchor="middle" dominant-baseline="central">R² del inductor</text><text class="ts" x="340" y="210" text-anchor="middle" dominant-baseline="central">Pendiente con intervalo</text><text class="ts" x="340" y="228" text-anchor="middle" dominant-baseline="central">Error fuera de muestra</text></g>
<g class="c-teal"><rect x="440" y="90" width="180" height="200" rx="6" stroke-width="0.5"/><text class="th" x="530" y="112" text-anchor="middle" dominant-baseline="central">12+ meses</text><text class="ts" x="530" y="132" text-anchor="middle" dominant-baseline="central">Compara inductores</text><text class="ts" x="530" y="150" text-anchor="middle" dominant-baseline="central">Elige el de menor error</text><text class="ts" x="530" y="168" text-anchor="middle" dominant-baseline="central">Curva: error baja</text></g>
<line x1="60" y1="290" x2="620" y2="290" stroke="#5F5E5A" stroke-width="0.5"/><line x1="60" y1="312" x2="618" y2="312" class="arr" marker-end="url(#arrow2)"/>
<text class="ts" x="340" y="330" text-anchor="middle">Más meses de historia = afirmación más fuerte</text>
<g class="c-purple"><rect x="60" y="350" width="560" height="56" rx="8" stroke-width="0.5"/><text class="th" x="340" y="370" text-anchor="middle" dominant-baseline="central">Prueba central: ABC contra tasa única tradicional</text><text class="ts" x="340" y="390" text-anchor="middle" dominant-baseline="central">Mismas órdenes, mismo mes: ¿cuál se acerca más al costo real?</text></g></svg>
</div><div><svg viewBox="0 0 680 440" role="img"><title>Cotizar frente a presupuestar</title><defs><marker id="arrow3" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M2 1L8 5L2 9" fill="none" stroke="context-stroke" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></marker></defs>
<rect class="box" x="180" y="30" width="320" height="56" rx="8" stroke-width="0.5"/><text class="th" x="340" y="50" text-anchor="middle" dominant-baseline="central">Fuente común: costo real (A)</text><text class="ts" x="340" y="70" text-anchor="middle" dominant-baseline="central">Tasas, recetas, capacidad, precios</text>
<path d="M260 86 L260 104 L185 104 L185 128" fill="none" stroke="#5F5E5A" stroke-width="1.5" marker-end="url(#arrow3)"/><path d="M420 86 L420 104 L495 104 L495 128" fill="none" stroke="#5F5E5A" stroke-width="1.5" marker-end="url(#arrow3)"/>
<g class="c-purple"><rect x="50" y="130" width="270" height="180" rx="10" stroke-width="0.5"/><text class="th" x="185" y="152" text-anchor="middle" dominant-baseline="central">Cotizar (un pedido)</text><text class="ts" x="70" y="182" dominant-baseline="central">Usa tasas: costo ÷ capacidad</text><text class="ts" x="70" y="206" dominant-baseline="central">Ocio: no se cobra</text><text class="ts" x="70" y="230" dominant-baseline="central">Horizonte: días o semanas</text><text class="ts" x="70" y="254" dominant-baseline="central">Sin caja (solo condición de pago)</text><text class="ts" x="70" y="282" dominant-baseline="central">Pregunta: ¿a cuánto lo vendo?</text></g>
<g class="c-teal"><rect x="360" y="130" width="270" height="180" rx="10" stroke-width="0.5"/><text class="th" x="495" y="152" text-anchor="middle" dominant-baseline="central">Presupuestar (todo el plan)</text><text class="ts" x="380" y="182" dominant-baseline="central">Usa montos totales del mes</text><text class="ts" x="380" y="206" dominant-baseline="central">Ocio: sí aparece, es costo</text><text class="ts" x="380" y="230" dominant-baseline="central">Horizonte: meses</text><text class="ts" x="380" y="254" dominant-baseline="central">Devengo y caja por ticket</text><text class="ts" x="380" y="282" dominant-baseline="central">Pregunta: ¿cumplo y me alcanza?</text></g>
<path d="M185 310 L185 382 L218 382" fill="none" stroke="#5F5E5A" stroke-width="1.5" marker-end="url(#arrow3)"/>
<rect class="box" x="220" y="356" width="240" height="52" rx="8" stroke-width="0.5"/><text class="th" x="340" y="374" text-anchor="middle" dominant-baseline="central">Pedido aceptado</text><text class="ts" x="340" y="393" text-anchor="middle" dominant-baseline="central">= ticket comprometido en B</text>
<path d="M460 382 L495 382 L495 314" fill="none" stroke="#5F5E5A" stroke-width="1.5" marker-end="url(#arrow3)"/></svg>
</div></div>
<h2>CÓDIGO: LO QUE CORRE Y LO QUE NO</h2>
<svg viewBox="0 0 1200 150" aria-label="Código activo e inactivo"><g id="cod"></g></svg>
</div>
<script>
const D=__DATA__;
const NS='http://www.w3.org/2000/svg';
const el=(p,t,a,txt)=>{const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);if(txt!=null)e.textContent=txt;p.appendChild(e);return e};
const S={ok:'#2f9e6a',warn:'#e39b12',bad:'#d6453d',na:'#c3c8cf'};
const F={libro:'#3b7dd8',calc:'#2f9e6a',decision:'#7a5bd1',repite:'#d6453d',supuesto:'#e39b12',tecnico:'#8a8f98'};
// recorrido
const P=[['📗','Libro'],['✔','Revisa'],['⇅','Ordena'],['⚙','Reparte'],['📊','Resultado'],['🖥','Pantallas']];
const pipe=document.getElementById('pipe');
P.forEach(([ic,t],i)=>{const x=30+i*195;el(pipe,'circle',{cx:x+40,cy:50,r:36,fill:i==3?'#dff3e9':'#fff',stroke:'#7d8796','stroke-width':2});el(pipe,'text',{x:x+40,y:60,'text-anchor':'middle','font-size':28},ic);el(pipe,'text',{x:x+40,y:108,'text-anchor':'middle','font-size':14,'font-weight':700},t);if(i<5)el(pipe,'path',{d:`M${x+80} 50H${x+150}`,stroke:'#8d95a3','stroke-width':2.5,'marker-end':'url(#a)'});});
el(pipe,'path',{d:'M1063 118Q620 175 88 118',fill:'none',stroke:'#8d95a3','stroke-width':1.6,'stroke-dasharray':'5 5','marker-end':'url(#a)'});
// destinos
const M=document.getElementById('mapa');const cw=196;let sel=null;
D.forEach((g,ci)=>{const x=6+ci*cw;el(M,'rect',{x,y:4,width:cw-10,height:36,rx:10,fill:g.c});el(M,'text',{x:x+(cw-10)/2,y:28,'text-anchor':'middle',fill:'#fff','font-size':15,'font-weight':700},g.d);
 g.m.forEach((m,ri)=>{const y=52+ri*60;const n=el(M,'g',{class:'nodo',tabindex:0});n.dataset.id=m.id;
  el(n,'rect',{class:'b',x,y,width:cw-10,height:52,rx:9,fill:'#fff',stroke:g.c,'stroke-width':1.5});
  el(n,'text',{x:x+10,y:y+21,'font-size':13,'font-weight':650},m.n);
  m.s.forEach((s,k)=>el(n,'circle',{cx:x+16+k*16,cy:y+38,r:6,fill:S[s]}));
  if(m.h.length){el(n,'circle',{cx:x+cw-26,cy:y+30,r:11,fill:'#d6453d'});el(n,'text',{x:x+cw-26,y:y+35,'text-anchor':'middle',fill:'#fff','font-size':13,'font-weight':700},m.h.length);}
  n.addEventListener('click',()=>abrir(m,g,n));n.addEventListener('keydown',e=>{if(e.key==='Enter')abrir(m,g,n)});
 });});
function wrapTxt(p,x,y,t,o){el(p,'text',Object.assign({x,y,'font-size':13},o||{}),t)}
function abrir(m,g,n){if(sel)sel.classList.remove('sel');sel=n;n.classList.add('sel');const R=document.getElementById('det');R.innerHTML='';
 el(R,'rect',{x:2,y:2,width:1196,height:346,rx:14,fill:'#fff',stroke:g.c,'stroke-width':2});
 el(R,'text',{x:20,y:30,'font-size':17,'font-weight':700,fill:g.c},`${g.d} › ${m.n}`);
 const ins=m.i.length?m.i:[['—','tecnico']];const cy=180,bx=470;
 ins.forEach(([t,f],k)=>{const y=cy-(ins.length-1)*22+k*44;el(R,'rect',{x:30,y:y-17,width:250,height:34,rx:17,fill:F[f],opacity:.15});el(R,'rect',{x:30,y:y-17,width:10,height:34,rx:5,fill:F[f]});wrapTxt(R,50,y+5,t);el(R,'path',{d:`M282 ${y}C380 ${y} 380 ${cy} ${bx-4} ${cy}`,fill:'none',stroke:F[f],'stroke-width':2.2,opacity:.8});});
 el(R,'circle',{cx:bx+60,cy,r:58,fill:g.c,opacity:.12,stroke:g.c,'stroke-width':2});el(R,'text',{x:bx+60,y:cy+10,'text-anchor':'middle','font-size':30},'⚙');
 m.o.forEach((t,k)=>{const y=cy-(m.o.length-1)*24+k*48;el(R,'path',{d:`M${bx+120} ${cy}C${bx+200} ${cy} ${bx+200} ${y} ${bx+250} ${y}`,fill:'none',stroke:'#2f9e6a','stroke-width':2.2});el(R,'rect',{x:bx+252,y:y-17,width:190,height:34,rx:8,fill:'#dff3e9',stroke:'#2f9e6a'});wrapTxt(R,bx+264,y+5,t);});
 const dx=bx+470;el(R,'path',{d:`M${bx+442} ${cy}H${dx}`,stroke:'#7a5bd1','stroke-width':2.2,'marker-end':'url(#a)'});
 el(R,'rect',{x:dx+4,y:cy-26,width:220,height:52,rx:26,fill:'#efe9fb',stroke:'#7a5bd1','stroke-width':2});el(R,'text',{x:dx+114,y:cy-4,'text-anchor':'middle','font-size':11,fill:'#5b6474'},'PERMITE');el(R,'text',{x:dx+114,y:cy+14,'text-anchor':'middle','font-size':14,'font-weight':700},m.dec);
 const C=['Datos','Oria','Práctico','Rápido','Formato'];m.s.forEach((s,k)=>{const x=330+k*110;el(R,'circle',{cx:x,cy:42,r:11,fill:S[s]});el(R,'text',{x:x+16,y:47,'font-size':12,fill:'#5b6474'},C[k]);});
 m.h.forEach((h,k)=>{const x=20+k*260;el(R,'rect',{x,y:310,width:245,height:28,rx:14,fill:'#fbe3e0'});el(R,'text',{x:x+14,y:329,'font-size':13,fill:'#a32117','font-weight':600},'✘ '+h);});
}
abrir(D[0].m[0],D[0],M.querySelector('.nodo'));
// reparto
const RP=document.getElementById('rep');
const E=[['P1-P3','Directos','→ orden'],['P4A','Indirectos','→ centros'],['P4B','Apoyo','→ productivos','⟲'],['P4D','Centros','→ actividades'],['P4E','Escalonado','estrat.→apoyo→oper.','⟲'],['P4C','Inductor','→ orden'],['P5-P7','Adm, ventas, fin.','→ orden']];
E.forEach(([c,a,b,r],i)=>{const x=10+i*170;el(RP,'rect',{x,y:10,width:150,height:76,rx:12,fill:'#fff',stroke:r?'#7a5bd1':'#2f9e6a','stroke-width':2});el(RP,'text',{x:x+75,y:34,'text-anchor':'middle','font-size':15,'font-weight':800},c);el(RP,'text',{x:x+75,y:54,'text-anchor':'middle','font-size':12.5},a);el(RP,'text',{x:x+75,y:72,'text-anchor':'middle','font-size':12,fill:'#5b6474'},b);if(r)el(RP,'text',{x:x+140,y:28,'text-anchor':'end','font-size':16,fill:'#7a5bd1'},r);if(i<6)el(RP,'path',{d:`M${x+150} 48H${x+168}`,stroke:'#8d95a3','stroke-width':2,'marker-end':'url(#a)'});});
el(RP,'text',{x:10,y:110,'font-size':12,fill:'#7a5bd1'},'⟲ recíproco entre pares del mismo nivel');
function mat(x,tit,filas,res){el(RP,'text',{x,y:138,'font-size':13,'font-weight':700},tit);const cols=['','CAL','MANT','TALLER','Σ'];cols.forEach((c,k)=>el(RP,'text',{x:x+40+k*90,y:160,'text-anchor':'middle','font-size':12,fill:'#5b6474'},c));filas.forEach((f,k)=>f.forEach((v,j)=>{el(RP,'rect',{x:x+j*90-5,y:168,width:86,height:30,fill:j==4?'#dff3e9':(j? '#fff':'#eef1f5'),stroke:'#c9ced6'});el(RP,'text',{x:x+40+j*90-5,y:188,'text-anchor':'middle','font-size':13},v);}));el(RP,'text',{x,y:222,'font-size':12,fill:'#5b6474'},res);}
mat(20,'① Configuración: cuánto le toca',[['Alquiler','10','20','70','100']],'criterio DIST_ALQ');
mat(620,'② Cálculo: 498 × medida ÷ 100',[['Alquiler','49.8','99.6','348.6','498 ✔']],'lo repartido = lo gastado');
el(RP,'text',{x:540,y:190,'font-size':26,fill:'#8d95a3'},'⇒');
el(RP,'text',{x:1180,y:245,'text-anchor':'end','font-size':12,fill:'#2f9e6a','font-weight':600},'✔ la pantalla las muestra en Ruta de la orden (C37-2)');
// código
const CD=document.getElementById('cod');const G=[['Corre',51,'#2f9e6a'],['Analítica antigua',21,'#d6453d'],['Cáscaras sin cálculo',4,'#e39b12'],['Métodos sueltos',7,'#e39b12'],['Herramientas de prueba',5,'#c3c8cf'],['Tramos (sin conectar)',1,'#7a5bd1']];
const tot=G.reduce((a,g)=>a+g[1],0);let x=10;G.forEach(([t,n,c],i)=>{const w=1180*n/tot;el(CD,'rect',{x,y:20,width:w-2,height:46,rx:6,fill:c});if(w>40)el(CD,'text',{x:x+w/2,y:49,'text-anchor':'middle',fill:'#fff','font-size':15,'font-weight':800},n);const ly=i%2?120:94;el(CD,'path',{d:`M${x+w/2} 68V${ly-14}`,stroke:c,'stroke-width':1.5});el(CD,'text',{x:x+w/2,y:ly,'text-anchor':i==0?'middle':'middle','font-size':12.5,'font-weight':600,fill:'#1d2433'},w>40?t:`${t} (${n})`);x+=w;});
</script></body></html>
