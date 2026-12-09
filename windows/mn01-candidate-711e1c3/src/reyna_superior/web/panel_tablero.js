/* T07 — Tablero dinámico. Lee solo la vista sellada que devuelve /api/superior/tablero/vista:
   KPIs, gráfico y tabla se pintan de ese mismo objeto; no se recalcula nada en el navegador.
   Cambiar empresa limpia el estado y descarta respuestas en vuelo de la selección anterior. */
(function(){
const R=window.REYNA;
const SINTESIS=[['TOTAL','Total'],['POR_PERIODO','Por periodo'],['POR_RECURSO','Por recurso'],['POR_OBJETO','Por objeto'],['POR_ACTIVIDAD','Por actividad'],['POR_ESCENARIO','Por escenario']];
const fmt=(v)=>v===null||v===undefined?'—':Number(v).toLocaleString('es-PE',{minimumFractionDigits:0,maximumFractionDigits:2});
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const ESTILO=`<style id="t07-estilo">
.t07{--s1:#257de0;--s2:#f47230;--grid:#e6e9ee;--txt2:#5b6573}
.t07 .ctrl{display:flex;flex-wrap:wrap;gap:10px;align-items:flex-start}
.t07 .ctrl>.btn{margin-top:21px}.t07 .ctrl input{width:110px;min-width:0}
.t07 .ctrl label{display:flex;flex-direction:column;font-size:13px;color:var(--txt2);gap:3px;min-width:0;max-width:100%}
.t07 .ctrl label:first-child{flex:1 1 280px}.t07 .ctrl label:first-child select{width:100%}
.t07 .ctrl .campo-err{max-width:240px}.t07 .ctrl label:first-child .campo-err{max-width:none}
.t07 .ctrl select,.t07 .ctrl input{font:inherit;padding:6px 8px;border:1px solid #c9d1da;border-radius:6px;min-width:120px;max-width:100%}
.t07 .ident{font-size:12px;color:var(--txt2);margin:8px 0;word-break:break-all}
.t07 .kpis{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:10px;margin:10px 0}
.t07 .kpi{border:1px solid #dde2e8;border-radius:8px;padding:10px;background:#fff}
.t07 .kpi .et{font-size:12px;color:var(--txt2)}.t07 .kpi .v{font-size:22px;font-weight:600;font-variant-numeric:tabular-nums;margin:2px 0}
.t07 .kpi .m{font-size:11px;color:var(--txt2)}
.t07 .nat{display:inline-block;border-radius:10px;padding:0 7px;font-size:11px;border:1px solid #c9d1da}
.t07 .nat.OBSERVADO{background:#e7f4ea;border-color:#9ccaa8}.t07 .nat.ESTIMADO{background:#eef3fb;border-color:#a9c3ea}
.t07 .nat.NO_ESTIMABLE,.t07 .nat.SIN_DATOS{background:#fbeeee;border-color:#e2aaaa}
.t07 .grafico{position:relative;overflow-x:auto}.t07 svg text{font-size:11px;fill:#5b6573}
.t07 .leyenda{display:flex;gap:14px;font-size:12px;margin:6px 0}.t07 .leyenda i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:middle}
.t07 .tip{position:absolute;pointer-events:none;background:#1d2430;color:#fff;font-size:12px;padding:6px 8px;border-radius:6px;display:none;white-space:nowrap}
.t07 .aviso{background:#fff4d6;border:1px solid #f0d58a;border-radius:6px;padding:6px 10px;font-size:13px;margin:6px 0}
</style>`;

window.panel_tablero=function(el){
  if(!document.getElementById('t07-estilo'))document.head.insertAdjacentHTML('beforeend',ESTILO);
  const st={emp:null,fuentes:[],vista:null,gen:0};
  el.innerHTML=`<div class="card t07" id="t07">
   <h3>Selección</h3>
   <div class="ctrl" role="group" aria-label="Controles del tablero">
    <label>Fuente sellada<select id="t07-fuente" data-campo="sello"></select></label>
    <label>Síntesis<select id="t07-sintesis" data-campo="sintesis">${SINTESIS.map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</select></label>
    <label>Ámbito<select id="t07-ambito" data-campo="ambito"><option value="">Empresa (todo)</option></select></label>
    <label>Desde<input id="t07-desde" data-campo="desde" placeholder="AAAA-MM" inputmode="numeric" size="8"></label>
    <label>Hasta<input id="t07-hasta" data-campo="hasta" placeholder="AAAA-MM" inputmode="numeric" size="8"></label>
    <label>Modo<select id="t07-modo" data-campo="modo"><option value="DETERMINISTICO">Determinístico</option><option value="ESTOCASTICO">Estocástico</option></select></label>
    <button class="btn" id="t07-ver">Ver tablero</button>
   </div>
   <div id="t07-msg" aria-live="polite"></div>
   <div id="t07-cuerpo" data-estado="VACIO"></div></div>`;
  const $=s=>el.querySelector(s);
  const empInput=document.querySelector('#emp');
  async function cargarFuentes(porCambio){
    if(porCambio&&R.emp()===st.emp)return; // mismo valor: no se reinicia la selección
    const gen=++st.gen; st.emp=R.emp(); st.vista=null; st.fuentes=[];
    const cu=$('#t07-cuerpo');cu.innerHTML='';cu.dataset.estado='VACIO';cu.dataset.emp=st.emp;delete cu.dataset.selloVista;
    $('#t07-ambito').innerHTML='<option value="">Empresa (todo)</option>';
    $('#t07-fuente').innerHTML='<option value="">cargando…</option>';$('#t07-msg').innerHTML='';
    const r=await R.api('GET','/api/superior/tablero/fuentes?emp='+encodeURIComponent(st.emp));
    if(gen!==st.gen)return; // respuesta de una selección anterior: se descarta
    if(!r.json||!r.json.ok){$('#t07-fuente').innerHTML='';$('#t07-msg').innerHTML=`<p class="err">${esc(r.json?r.json.error.codigo+': '+r.json.error.mensaje:'error')}</p>`;return}
    st.fuentes=r.json.resultado.fuentes;
    if(!st.fuentes.length){$('#t07-fuente').innerHTML='<option value="">(sin fuentes selladas)</option>';
      $('#t07-cuerpo').dataset.estado='SIN_FUENTES';
      $('#t07-cuerpo').innerHTML=`<div class="aviso" id="t07-sin-fuentes">La empresa ${esc(st.emp)} no tiene resultados sellados (perfil T02 o cotización T04). Calcule primero; el tablero no muestra datos de otra selección.</div>`;return}
    $('#t07-fuente').innerHTML=st.fuentes.map(f=>`<option value="${esc(f.sello)}">${esc(f.tipo)} · ${esc(f.ts)} · ${esc(f.sello.slice(0,10))}</option>`).join('');
  }
  async function ver(){
    const ctl=el.querySelector('.ctrl');R.limpiarErrores&&R.limpiarErrores(ctl);
    const sello=$('#t07-fuente').value;if(!sello){R.errorCampo(ctl,{codigo:'CAMPO_REQUERIDO',mensaje:'Seleccione una fuente sellada (calcule primero en Perfil o Cotizador).'},$('#t07-fuente'));return}
    const amb=$('#t07-ambito').value;const ambito=amb?JSON.parse(amb):{};
    const body={emp:st.emp,sello,sintesis:$('#t07-sintesis').value,ambito,modo:$('#t07-modo').value};
    if($('#t07-desde').value)body.desde=$('#t07-desde').value; if($('#t07-hasta').value)body.hasta=$('#t07-hasta').value;
    const gen=st.gen;$('#t07-msg').textContent='calculando vista…';
    const r=await R.api('POST','/api/superior/tablero/vista',body);
    if(gen!==st.gen||body.emp!==R.emp())return;
    if(!r.json.ok){$('#t07-msg').textContent='';R.errorCampo(ctl,r.json.error);return}
    $('#t07-msg').textContent='';st.vista=r.json.resultado;pintar(st.vista);R.guia&&R.guia();
  }
  function opcionesAmbito(v){
    const sel=$('#t07-ambito');const actual=sel.value;
    const ops=['<option value="">Empresa (todo)</option>'];
    for(const [d,vals] of Object.entries(v.dimensiones)){if(d==='periodo')continue;for(const x of vals){const j=JSON.stringify({[d]:x});ops.push(`<option value='${esc(j)}'>${esc(d)}: ${esc(x)}</option>`)}}
    sel.innerHTML=ops.join('');if([...sel.options].some(o=>o.value===actual))sel.value=actual;
  }
  function kpiHtml(k){
    const nat=k.naturaleza||k.estado;const u=Array.isArray(k.unidad)?k.unidad.join(' | '):(k.unidad||'');
    const val=k.valor===null||k.valor===undefined?`<span class="nat ${esc(k.estado)}">${esc(k.estado)}</span>`:fmt(k.valor);
    return `<div class="kpi" data-kpi="${esc(k.cod)}" data-valor="${k.valor===null||k.valor===undefined?'':k.valor}" data-estado="${esc(k.estado)}">
      <div class="et">${esc(k.etiqueta)}</div><div class="v">${val}</div>
      <div class="m">${esc(u)} · <span class="nat ${esc(String(nat).split(':')[0])}">${esc(nat)}</span>${k.ausentes?` · ${k.ausentes} ausentes`:''}</div></div>`;
  }
  function grafico(v){
    const ss=v.series.filter(s=>s.puntos.length);if(!ss.length)return '<p class="sub">Sin puntos por periodo en esta selección.</p>';
    const per=ss[0].puntos.map(p=>p.x);const W=Math.max(360,per.length*ss.length*34+80),H=220,m={l:56,r:10,t:24,b:34};
    const ys=ss.flatMap(s=>s.puntos.map(p=>p.y)).filter(y=>y!==null);const max=Math.max(1,...ys);
    const iw=W-m.l-m.r,ih=H-m.t-m.b,bw=Math.min(26,(iw/per.length-8)/ss.length);
    const y=val=>m.t+ih-(val/max)*ih;let g='';
    for(let i=0;i<=4;i++){const vy=max*i/4;g+=`<line x1="${m.l}" x2="${W-m.r}" y1="${y(vy)}" y2="${y(vy)}" stroke="var(--grid)"/><text x="${m.l-6}" y="${y(vy)+4}" text-anchor="end">${fmt(vy)}</text>`}
    const idxCorte=per.indexOf(v.identidad.periodo_corte);
    per.forEach((p,i)=>{const cx=m.l+iw*(i+.5)/per.length;
      ss.forEach((s,j)=>{const pt=s.puntos[i];const x=cx-(ss.length*bw+2*(ss.length-1))/2+j*(bw+2);
        if(pt.y===null){g+=`<text x="${x+bw/2}" y="${m.t+ih-4}" text-anchor="middle">n/e</text>`;return}
        const h=Math.max(0,m.t+ih-y(pt.y));const r=Math.min(4,bw/2,h);
        g+=`<path class="barra" data-serie="${esc(s.cod)}" data-x="${esc(p)}" data-y="${pt.y}" data-tramo="${esc(pt.tramo)}" fill="var(--s${j+1})" ${pt.tramo==='FUTURO'?'fill-opacity=".75"':''}
          d="M${x},${m.t+ih} V${y(pt.y)+r} Q${x},${y(pt.y)} ${x+r},${y(pt.y)} H${x+bw-r} Q${x+bw},${y(pt.y)} ${x+bw},${y(pt.y)+r} V${m.t+ih} Z"><title>${esc(s.etiqueta)} ${esc(p)}: ${fmt(pt.y)} (${esc(pt.tramo)}, ${esc(pt.naturaleza)})</title></path>`});
      g+=`<text x="${cx}" y="${H-18}" text-anchor="middle">${esc(p)}</text><text x="${cx}" y="${H-5}" text-anchor="middle">${esc(ss[0].puntos[i].tramo.toLowerCase())}</text>`});
    if(idxCorte>=0){const xc=m.l+iw*(idxCorte+1)/per.length;g+=`<line x1="${xc}" x2="${xc}" y1="${m.t}" y2="${m.t+ih}" stroke="#5b6573" stroke-dasharray="3 3"/><text x="${xc+4}" y="${m.t-10}">futuro →</text>`}
    g+=`<line x1="${m.l}" x2="${W-m.r}" y1="${m.t+ih}" y2="${m.t+ih}" stroke="#9aa4b1"/>`;
    const ley=ss.length>1?`<div class="leyenda">${ss.map((s,j)=>`<span><i style="background:var(--s${j+1})"></i>${esc(s.etiqueta)} (${esc(s.unidad)})</span>`).join('')}</div>`:'';
    return ley+`<div class="grafico"><svg id="t07-svg" width="${W}" height="${H}" role="img" aria-label="Costos por periodo; los valores exactos están en la tabla">${g}</svg><div class="tip" id="t07-tip"></div></div>`;
  }
  function tabla(v){
    const cols=v.columnas;
    return `<div class="res"><table id="t07-tabla"><thead><tr><th>${esc(v.identidad.sintesis)}</th>${v.identidad.sintesis==='POR_PERIODO'?'<th>Tramo</th>':''}${cols.map(c=>`<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>
     ${v.filas.map(f=>`<tr data-clave="${esc(f.clave)}"><td>${esc(f.clave)}</td>${f.tramo?`<td>${esc(f.tramo)}</td>`:''}${cols.map(c=>{const x=f[c];
       return x.valor===null?`<td class="num" data-col="${esc(c)}" data-valor="">${esc(x.estado)}</td>`:`<td class="num" data-col="${esc(c)}" data-valor="${x.valor}" title="${esc((Array.isArray(x.unidad)?x.unidad.join('|'):x.unidad)+' · '+x.naturaleza)}">${fmt(x.valor)}</td>`}).join('')}</tr>`).join('')}
     </tbody></table></div>`;
  }
  function pintar(v){
    opcionesAmbito(v);const id=v.identidad;const c=$('#t07-cuerpo');
    c.dataset.estado=v.estado;c.dataset.emp=id.emp;c.dataset.selloVista=id.sello_vista;
    const obs=v.naturaleza.observado;
    const rg=v.riesgo;const riesgoTxt=rg.metodo==='NINGUNO'?`<span class="nat SIN_DATOS">${esc(rg.estado)}</span> ${esc(rg.nota||'')}`:
      `${esc(rg.metodo)} (${esc(rg.estado)}): ${esc(rg.metrica||'')} entre ${fmt(rg.rango[0])} y ${fmt(rg.rango[1])}${rg.n?` · n=${rg.n}`:''}. ${esc(rg.nota||'')}`;
    const estoc=v.estocastico?(v.estocastico.estado==='DISPONIBLE'?'<div class="aviso">Bandas estocásticas disponibles.</div>':
      `<div class="aviso" id="t07-estoc">Modo estocástico: ${esc(v.estocastico.estado)} — ${esc(v.estocastico.motivo)}. ${esc(v.estocastico.nota)}</div>`):'';
    c.innerHTML=`<div class="ident" id="t07-ident">Empresa <b>${esc(id.emp)}</b> · corte ${esc(id.corte)} · escenario ${esc(id.escenario)} · ${esc(id.sintesis)} · ámbito ${esc(JSON.stringify(id.ambito))} · ${esc(id.modo)} · horizonte futuro ≤ ${esc(id.limite_futuro)}<br>sello origen ${esc(id.sello_origen)} · vista ${esc(id.sello_vista)}</div>
     ${v.estado==='SIN_DATOS'?'<div class="aviso">Sin datos para esta selección (ausencia explícita, no cero).</div>':''}
     ${estoc}
     <div class="aviso" id="t07-observado" data-observado="${esc(obs.estado)}">Observado: <b>${esc(obs.estado)}</b> (${obs.n})${obs.nota?' — '+esc(obs.nota):''}. Estimado: ${v.naturaleza.conteo.ESTIMADO||0} hechos.</div>
     <div class="kpis" id="t07-kpis">${v.kpis.map(kpiHtml).join('')}</div>
     <h3>Por periodo</h3>${grafico(v)}
     <div class="sub" id="t07-riesgo">Riesgo: ${riesgoTxt}</div>
     <h3>Tabla (${esc(id.sintesis)})</h3>${tabla(v)}
     <p><a class="btn sec" id="t07-csv" href="#">Exportar CSV</a> <a class="btn sec" id="t07-xlsx" href="#">Exportar Excel</a></p>
     ${v.avisos.length?`<details><summary>Avisos (${v.avisos.length})</summary><pre>${esc(v.avisos.join('\n'))}</pre></details>`:''}`;
    const tip=$('#t07-tip');
    c.querySelectorAll('.barra').forEach(b=>{b.addEventListener('mousemove',e=>{if(!tip)return;tip.style.display='block';tip.textContent=b.querySelector('title').textContent;
      const r=c.querySelector('.grafico').getBoundingClientRect();tip.style.left=(e.clientX-r.left+12)+'px';tip.style.top=(e.clientY-r.top-28)+'px'});
      b.addEventListener('mouseleave',()=>{if(tip)tip.style.display='none'})});
    for(const f of ['csv','xlsx'])$('#t07-'+f).onclick=async e=>{e.preventDefault();
      const r=await R.api('GET',`/api/superior/tablero/exportar?emp=${encodeURIComponent(id.emp)}&vista=${id.sello_vista}&formato=${f}`);
      if(r.blob){const a=document.createElement('a');a.href=URL.createObjectURL(r.blob);a.download=`tablero_${id.emp}_${id.sello_vista.slice(0,8)}.${f}`;document.body.appendChild(a);a.click();a.remove();R.guia&&R.guia()}
      else $('#t07-msg').innerHTML=`<p class="err">${esc(r.json.error.codigo)}</p>`};
  }
  $('#t07-ver').onclick=ver;
  ['#t07-sintesis','#t07-ambito','#t07-modo'].forEach(s=>$(s).addEventListener('change',()=>{if(st.vista)ver()}));
  $('#t07-fuente').addEventListener('change',()=>{$('#t07-ambito').value='';if(st.vista)ver()});
  if(empInput&&!empInput.dataset.t07){empInput.dataset.t07='1';empInput.addEventListener('change',()=>{if(document.getElementById('t07'))window.__t07_recargar&&window.__t07_recargar(true)})}
  window.__t07_recargar=cargarFuentes;
  cargarFuentes();
};
})();
