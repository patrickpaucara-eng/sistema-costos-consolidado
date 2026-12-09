/* T11 — Propuestas: lista y comparación de alternativas desde la propuesta guardada (misma identidad que el informe). */
(function(){
const R=window.REYNA;
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const fmt=v=>v===null||v===undefined?'—':Number(v).toLocaleString('es-PE',{maximumFractionDigits:2});
window.panel_prescriptiva=function(el){
  el.innerHTML='<div class="card" id="t11"><h3>Propuestas de la empresa</h3><div id="t11-lista" aria-live="polite">cargando…</div><div id="t11-detalle"></div></div>';
  const $=s=>el.querySelector(s);
  async function lista(){
    const emp=R.emp();const r=await R.api('GET','/api/superior/prescriptiva/listar?emp='+encodeURIComponent(emp));
    if(!r.json.ok){$('#t11-lista').innerHTML=`<p class="err">${esc(r.json.error.codigo)}</p>`;return}
    const ps=r.json.resultado;
    if(!ps.length){$('#t11-lista').innerHTML='<p class="sub">Sin propuestas. Cree una desde un diagnóstico (T09) o un ranking de relevancia (T10).</p>';$('#t11-detalle').innerHTML='';return}
    $('#t11-lista').innerHTML=`<table><thead><tr><th>Código</th><th>Versión</th><th>Estado</th><th>Recomendación</th><th>Problema</th></tr></thead><tbody>${ps.map(p=>
      `<tr><td><button class="btn sec" data-cod="${esc(p.cod)}">${esc(p.cod)}</button></td><td>${p.ver}</td><td>${esc(p.estado)}</td><td>${esc(p.recomendacion)}</td><td>${esc(p.problema)}</td></tr>`).join('')}</tbody></table>`;
    $('#t11-lista').querySelectorAll('button[data-cod]').forEach(b=>b.onclick=()=>ver(b.dataset.cod));
  }
  async function ver(cod){
    const emp=R.emp();const r=await R.api('GET',`/api/superior/prescriptiva/${encodeURIComponent(cod)}?emp=${encodeURIComponent(emp)}`);
    if(!r.json.ok){$('#t11-detalle').innerHTML=`<p class="err">${esc(r.json.error.codigo)}</p>`;return}
    const d=r.json.resultado;const escs=d.escenarios;
    $('#t11-detalle').innerHTML=`<h3 id="t11-titulo" tabindex="-1">Propuesta ${esc(d.cod)} v${d.version}</h3>
     <p class="sub" id="t11-ident">emp ${esc(d.emp)} · sello ${esc(d.sello)} · corte ${esc(d.corte)} · ${esc(d.periodos[0])}–${esc(d.periodos[d.periodos.length-1])}</p>
     <p>Problema (${esc(d.problema.tipo)}, evidencia <b>${esc(d.problema.evidencia)}</b>): ${esc(d.problema.descripcion)}</p>
     <p id="t11-rec" data-rec="${esc(d.recomendacion)}"><b>Recomendación: ${esc(d.recomendacion)}</b> — ${esc(d.motivo)}</p>
     <p class="sub">${esc(d.estado)}${d.aprobacion?` · ${esc(d.aprobacion.decision)} por ${esc(d.aprobacion.por)} · ${esc(d.aprobacion.ejecucion)}`:' · pendiente de aprobación humana'}</p>
     <div class="res"><table id="t11-tabla"><thead><tr><th>Alternativa</th><th>Veredicto</th><th>Acción / responsable sugerido</th><th>Costo impl.</th>${escs.map(e=>`<th>Efecto ${esc(e)}</th>`).join('')}<th>Por qué</th></tr></thead><tbody>
     ${d.alternativas.map(a=>`<tr data-alt="${esc(a.cod)}" data-veredicto="${esc(a.veredicto)}"><td>${esc(a.cod)}</td><td>${esc(a.veredicto)}</td><td>${esc(a.accion)}${a.responsable_sugerido?`<br><span class="sub">Responsable sugerido: ${esc(a.responsable_sugerido)}</span>`:''}</td>
       <td class="num">${a.costo_implementacion?fmt(a.costo_implementacion.monto):'NO DECLARADO'}</td>
       ${escs.map(e=>{const x=a.por_escenario[e];return x.estado==='ESTIMABLE'?`<td class="num" data-esc="${esc(e)}" data-valor="${x.efecto_resultado}">${fmt(x.efecto_resultado)}</td>`:`<td data-esc="${esc(e)}">${esc(x.estado)}</td>`}).join('')}
       <td>${esc(a.por_que)}</td></tr>`).join('')}</tbody></table></div>
     <p><a class="btn sec" href="#" id="t11-docx">Informe Word</a></p><p class="sub">${esc(d.nota_autoridad)}</p>`;
    $('#t11-titulo').focus();
    $('#t11-docx').onclick=async e=>{e.preventDefault();const x=await R.api('GET',`/api/superior/prescriptiva/informe?emp=${encodeURIComponent(emp)}&cod=${encodeURIComponent(cod)}&formato=docx`);
      if(x.blob){const a=document.createElement('a');a.href=URL.createObjectURL(x.blob);a.download=`propuesta_${cod}.docx`;document.body.appendChild(a);a.click();a.remove()}};
  }
  lista();
};
})();
