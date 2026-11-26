/* Interactive provider-rating chart. All data comes from the current profile. */
(() => {
 const series=[['rating','API-Football','#66e4ef'],['diretta_rating','Diretta','#ffcf73'],['vt90','VT90 puro','#b9f34a'],['vt90_calibrated','VT90 calibrato','#c6a3ff']];
 let resizeObserver=null;
 const preferences={window:'all',enabled:new Set(series.map(s=>s[0]))};
 const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const numeric=value=>value==null||value===''||typeof value==='boolean'?null:Number.isFinite(Number(value))?Number(value):null;
 const number=value=>numeric(value)==null?'Non disponibile':Number(value).toLocaleString('it-IT',{maximumFractionDigits:2});
 function prepareRows(rows,windowSize='all'){
  const chronological=rows.filter(r=>r.played&&r.source==='api_football').slice().reverse();
  return windowSize==='all'?chronological:chronological.slice(-Math.max(1,Number(windowSize)||chronological.length));
 }
 function roundLabel(row){
  const raw=String(row.round??'').trim();
  const match=raw.match(/^(?:(?:regular season|league stage|group stage|round|matchday|giornata)\s*[-:]?\s*)?(\d+)$/i);
  return match?'G'+match[1]:raw||row.date||'Data non disponibile';
 }
 function bonusItems(row){
  const values={goals:row.goals,assists:row.assists,...row.bonuses,yellow_cards:row.yellow_cards,red_cards:row.red_cards};
  const icons=[['goals','⚽','Gol'],['assists','🅰','Assist'],['penalty_goals','Ⓡ','Di cui su rigore'],['penalties_saved','🧤Ⓡ','Rigori parati'],['own_goals','↩⚽','Autogol'],['goals_conceded','🥅','Gol subiti'],['yellow_cards','🟨','Ammonizioni'],['red_cards','🟥','Espulsioni']];
  return icons.filter(([key])=>numeric(values[key])>0).map(([key,icon,label])=>({key,icon,label,count:Number(values[key])}));
 }
 function description(row,enabled=preferences.enabled){
  return [roundLabel(row),row.competition,row.date,[row.home_team,row.away_team].filter(Boolean).join(' – '),
   ...series.filter(([key])=>enabled.has(key)).map(([key,label])=>label+': '+number(row[key])),
   ...bonusItems(row).map(b=>b.label+': '+b.count)].filter(Boolean).join(' · ');
 }
 function svg(rows,enabled=preferences.enabled,selected=rows.length-1,layoutWidth=700){
  if(!rows.length)return '<p class="hint">Nessuna presenza disponibile per il grafico.</p>';
  const width=Math.max(260,layoutWidth,rows.length*44+40),left=34,right=width-24,top=20,bottom=176;
  const x=i=>rows.length===1?(left+right)/2:left+i*(right-left)/(rows.length-1),y=v=>bottom-Math.max(0,Math.min(10,Number(v)))*(bottom-top)/10;
  const grid=[0,2,4,6,8,10].map(v=>'<path d="M'+left+' '+y(v)+'H'+right+'" class="profile-chart-grid"/><text x="6" y="'+(y(v)+4)+'">'+v+'</text>').join('');
  const traces=series.filter(([key])=>enabled.has(key)).map(([key,label,color])=>{
   const segments=[];let points=[];
   rows.forEach((row,i)=>{if(numeric(row[key])==null){if(points.length)segments.push(points);points=[]}else points.push(x(i)+','+y(row[key]))});if(points.length)segments.push(points);
   return '<g data-chart-series="'+key+'">'+segments.map(points=>'<polyline points="'+points.join(' ')+'" fill="none" stroke="'+color+'" stroke-width="2.5"/>').join('')+rows.map((row,i)=>numeric(row[key])==null?'':'<circle cx="'+x(i)+'" cy="'+y(row[key])+'" r="3.5" fill="'+color+'"/>').join('')+'</g>';
  }).join('');
  const marks=rows.map((row,i)=>'<text class="profile-chart-round" text-anchor="middle" x="'+x(i)+'" y="199">'+escape(roundLabel(row).slice(0,16))+'</text>'+ (bonusItems(row).length?'<text class="profile-chart-event" text-anchor="middle" x="'+x(i)+'" y="221">'+escape(bonusItems(row).map(b=>b.icon+(b.count>1?b.count:'')).join(' '))+'</text>':'')).join('');
  const hitWidth=Math.min(48,(right-left)/Math.max(1,rows.length-1));
  const targets=rows.map((row,i)=>'<rect data-chart-point="'+i+'" tabindex="0" role="button" aria-label="'+escape(description(row,enabled))+'" x="'+(x(i)-hitWidth/2)+'" y="14" width="'+hitWidth+'" height="216" fill="transparent"><title>'+escape(description(row,enabled))+'</title></rect>').join('');
  return '<svg viewBox="0 0 '+width+' 240" style="min-width:'+width+'px" role="group" aria-label="Voti per giornata; seleziona una partita per voti e bonus">'+grid+'<path class="profile-chart-selected" d="M'+x(selected)+' 14V230"/>'+traces+marks+targets+'</svg>';
 }
 function mount(root,allRows,{renderBonuses}={}){
  if(!root)return;
  resizeObserver?.disconnect();
  root.innerHTML='<figure class="profile-chart"><figcaption>Andamento dei voti · giornate e bonus</figcaption><div class="profile-chart-controls"><div class="profile-chart-toggles" role="group" aria-label="Linee del grafico">'+series.map(([key,label,color])=>'<button type="button" data-chart-toggle="'+key+'" aria-pressed="'+preferences.enabled.has(key)+'" style="--chart-color:'+color+'">'+escape(label)+'</button>').join('')+'</div><label>Partite disputate<select data-chart-window aria-label="Numero di partite nel grafico">'+[['5','Ultime 5'],['10','Ultime 10'],['15','Ultime 15'],['20','Ultime 20'],['all','Tutte']].map(([value,label])=>'<option value="'+value+'"'+(preferences.window===value?' selected':'')+'>'+label+'</option>').join('')+'</select></label></div><p class="hint" data-chart-count></p><div class="profile-chart-scroll" data-chart-canvas></div><div class="profile-chart-detail" data-chart-detail aria-live="polite"></div><small>G indica la giornata della competizione. Tocca o seleziona una colonna per leggere voti e bonus; usa Tab e Invio da tastiera. Ⓡ indica i gol su rigore, già compresi nei gol. Le linee si interrompono se manca il voto.</small></figure>';
  let rows=[],selected=-1,lastWidth=0;
  const detail=root.querySelector('[data-chart-detail]'),canvas=root.querySelector('[data-chart-canvas]');
  function select(index){
   if(!rows[index])return;selected=index;const row=rows[index];
   const heading=[roundLabel(row),row.competition,row.date].filter(Boolean).join(' · ');
   const bonuses=renderBonuses?renderBonuses(row):bonusItems(row).map(b=>escape(b.icon+' '+b.label+': '+b.count)).join(' · ');
   detail.innerHTML='<strong>'+escape(heading)+'</strong><span>'+escape([row.home_team,row.away_team].filter(Boolean).join(' – '))+'</span><div class="profile-chart-values">'+series.filter(([key])=>preferences.enabled.has(key)).map(([key,label,color])=>'<span style="color:'+color+'">'+label+': <strong>'+escape(number(row[key]))+'</strong></span>').join('')+'</div><div class="profile-chart-bonuses">'+(bonuses||'<span class="hint">Nessun bonus indicato nei dati disponibili.</span>')+'</div>';
   canvas.querySelectorAll('[data-chart-point]').forEach(point=>point.setAttribute('aria-pressed',String(Number(point.dataset.chartPoint)===index)));
   const hit=canvas.querySelector('[data-chart-point="'+index+'"]');
   if(hit){const x=Number(hit.getAttribute('x'))+Number(hit.getAttribute('width'))/2;canvas.querySelector('.profile-chart-selected')?.setAttribute('d','M'+x+' 14V230')}
  }
  function draw(preserve=false){
   const previous=preserve?rows[selected]?.match_id:null;
   rows=prepareRows(allRows,preferences.window);selected=rows.findIndex(row=>row.match_id===previous);if(selected<0)selected=rows.length-1;
   lastWidth=Math.round(canvas.clientWidth||700);
   canvas.innerHTML=svg(rows,preferences.enabled,selected,lastWidth);
   root.querySelector('[data-chart-count]').textContent=rows.length+' presenze mostrate'+(!preferences.enabled.size?' · attiva una linea per confrontare i voti.':'');
   if(!rows.length){detail.innerHTML='';return}
   canvas.querySelectorAll('[data-chart-point]').forEach(point=>{
    const show=()=>select(Number(point.dataset.chartPoint));
    point.addEventListener('pointerenter',show);point.addEventListener('focus',show);point.addEventListener('click',show);
    point.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();show()}});
   });select(selected);
  }
  root.querySelectorAll('[data-chart-toggle]').forEach(button=>button.onclick=()=>{
   const key=button.dataset.chartToggle;if(preferences.enabled.has(key))preferences.enabled.delete(key);else preferences.enabled.add(key);
   button.setAttribute('aria-pressed',String(preferences.enabled.has(key)));draw();
  });
  root.querySelector('[data-chart-window]').onchange=event=>{preferences.window=event.target.value;draw()};
  draw();
  if(typeof ResizeObserver!=='undefined'){
   const observer=new ResizeObserver(()=>{if(!root.isConnected){observer.disconnect();return}const width=Math.round(canvas.clientWidth);if(width>0&&width!==lastWidth)draw(true)});
   resizeObserver=observer;observer.observe(canvas);
  }
 }
 window.ProfileRatingChart={prepareRows,roundLabel,bonusItems,description,svg,mount};
})();
