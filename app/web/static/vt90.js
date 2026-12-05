/* Shared VT90 display and its own fantasy-vote catalogue. */
(() => {
 const number=(v,d=1)=>v==null?'—':Number(v).toLocaleString('it-IT',{minimumFractionDigits:d,maximumFractionDigits:d});
 const value=(v,row={})=>v==null?`<span class="muted-value">${row.vt90_status==='sv'?'S.V.':'—'}</span>`:`<strong class="vt90-value">${esc(number(v,row.vt90_sample_size!==undefined?2:1))}</strong>`;
 const labels={coinvolgimento_gioco:'Coinvolgimento nel gioco',malus_individuali_aggiuntivi:'Malus individuali aggiuntivi',occasioni_mancate_fallback:'Occasioni mancate senza xG · massimo −0,30',av_qualita_tiri:'Qualità delle conclusioni · xGOT e pali',av_spreco_xg:'Occasioni non concretizzate · xG',av_creazione:'Creazione di occasioni · xA',av_precisione_meta:'Precisione e metà campo avversaria',av_distribuzione:'Cross e lanci precisi',av_progressione:'Conduzioni progressive',av_controlli:'Controlli sbagliati oltre la tolleranza',av_difesa:'Interventi, recuperi e spazzate',av_duelli:'Duelli a terra e aerei',tiri_in_porta_non_gol:'Tiri in porta esclusi i gol',tiri_non_nello_specchio:'Tiri non nello specchio',fuorigioco:'Fuorigioco',passaggi_chiave:'Passaggi chiave',scarto_precisione_passaggi:'Precisione passaggi: scarto dal target',dribbling_riusciti:'Dribbling riusciti',dribbling_subiti:'Dribbling subiti',saldo_duelli:'Duelli vinti − persi',interventi_difensivi:'Interventi difensivi',intercetti:'Intercetti',tiri_respinti:'Tiri respinti',respinte_spazzate:'Respinte / spazzate',falli_subiti:'Falli subiti',falli_commessi:'Falli commessi',parate:'Parate · 0,45 × √parate',gol_subiti_ponderati:'Gol subiti ponderati',impatto_gol_subiti:'Impatto dei gol subiti',efficacia_parate:'Malus efficacia parate',dribbling_falliti:'Dribbling falliti',rigori_causati:'Rigori causati',rigori_procurati:'Rigori procurati',rigori_parati:'Rigori parati',rigori_sbagliati:'Rigori sbagliati',autogol:'Autogol',ammonizioni:'Ammonizioni',espulsioni_dirette:'Espulsioni dirette',gol_azione:'Gol su azione',gol_rigore:'Gol su rigore',assist:'Assist',espulsioni:'Espulsioni',gol_subiti:'Gol subiti'};
 function breakdown(data,fantasy=false){
  const b=data.breakdown||{},ui=window.FootballPresentation;
  if(b.motivo_sv){const reasons={meno_di_15_minuti_senza_eventi_decisivi:'Meno di 15 minuti senza eventi decisivi: S.V.',statistiche_non_disponibili:'Statistiche individuali non disponibili.',minutaggio_non_disponibile:'Minutaggio non disponibile.',ruolo_non_disponibile:'Ruolo non disponibile.'};return `<p class="hint">${esc(reasons[b.motivo_sv]||b.motivo_sv)}</p>`}
  const events=[];
  for(const [kind,list] of [['Gol',b.eventi?.gol?.dettagli||[]],['Assist',b.eventi?.assist?.dettagli||[]]])list.forEach((r,i)=>events.push([`${kind} ${i+1}${r.su_rigore?' · rigore':''}`,r.contesto_disponibile?`${r.gol_fatti_prima}–${r.gol_subiti_prima}`:'Parziale non disponibile',number(r.clutch,2),number(r.contributo,3)]));
  for(const [key,r] of Object.entries(b.eventi||{})){if(['gol','assist'].includes(key))continue;events.push([labels[key]||key,r.conteggio??'Non disponibile',number(r.peso,2),number(r.contributo,3)])}
  const manualLabels={ERR_PORTIERE_GOL:'Errore portiere che causa gol',ERR_MOVIMENTO_GOL:'Errore che causa gol',ERR_NON_GOL:'Errore grave senza gol subito',GOL_SBAGLIATO_CLAM:'Gol clamoroso sbagliato',RIGORE_CAUSATO_GOL:'Rigore causato e segnato',RIGORE_CAUSATO_NO_GOL:'Rigore causato e non segnato',ESPULSIONE_CLAMOROSA:'Espulsione per reazione',SALVATAGGIO_MIRACOLO:'Salvataggio sulla linea / intervento prodigioso'};
  const manualRows=(b.eventi_manuali||[]).map(e=>{const impact=(e.impatto>0?'+':'')+number(e.impatto,2);return [esc((manualLabels[e.codice_evento]||e.codice_evento)+' · '+(e.gravita==='AUTO_OPTA'?'automatico · da verificare':e.gravita==='GRAVISSIMO'?'gravissimo':'grave')),'1',esc(impact),esc(impact),esc(impact)]});
  const stats=[];let manualInserted=false;
  for(const [key,r] of Object.entries(b.statistiche||{})){
   if(r.sostituito_da)continue
   stats.push([esc(labels[key]||key),esc(number(r.valore,2)),esc(number(r.peso,3)),esc(number(r.contributo,3)),esc(number(r.contributo_ridistribuito,3))]);
   if(key==='scarto_precisione_passaggi'||key==='av_precisione_meta'){stats.push(...manualRows);manualInserted=true}
  }
  if(!manualInserted)stats.push(...manualRows);
  const blocks={finalizzazione:'finalizzazione',creazione:'creazione',distribuzione:'distribuzione',progressione:'progressione',controllo:'controllo del pallone',difesa:'difesa',duelli:'duelli'};
  const advanced=b.avanzate||{},mode=b.modalita_calcolo==='ADVANCED';
  const modeInfo=mode?`Statistiche avanzate nei blocchi: ${(advanced.blocchi_usati||[]).map(k=>blocks[k]||k).join(', ')}. Gli altri contributi seguono il modello BASE.`:b.ruolo==='PORTIERE'?'Modello BASE: regole portiere su parate e gol subiti.':'Modello BASE: nessun blocco avanzato utilizzabile per questa prestazione.';
  let html=`<div class="vt90-audit"><h3>Come nasce il voto Tattica90</h3>${ui.cards([['VT90',data.vt90],['Base',b.base],['Eventi decisivi',b.livello_2],['Statistiche prima dei minuti',b.livello_3_limitato],['Fattore minuti',b.k_min]])}<p class="hint">${esc(b.ruolo)} · ${esc(b.minuti)} minuti · copertura delle metriche ${esc(number((b.copertura_metriche||0)*100,1))}%. Pesi euristici del modello ${esc(b.versione)}, ancora da validare su un campione di riferimento.</p><p class="hint"><strong>${mode?'ADVANCED':'BASE_FALLBACK'}</strong> · ${esc(modeInfo)}</p><h4>Eventi decisivi</h4>${ui.table(['Evento','Conteggio / parziale','Peso / clutch','Contributo'],events.map(r=>r.map(esc)))}<h4>Statistiche individuali</h4>${ui.table(['Voce','Valore','Peso','Contributo','Osservato'],stats)}<p class="hint">Le metriche mancanti restano ignote e non amplificano i contributi disponibili. Il contributo statistico è limitato fra −1,50 e +2,50, poi moltiplicato per min(1, minuti / 70). Gli eventi decisivi non usano questo fattore.</p>${(b.avvisi||[]).map(a=>`<p class="hint">${esc(a)}</p>`).join('')}`;
  const involvement=b.coinvolgimento||{},extra=b.malus_individuali||{};
  const componentLabels={progressione:'Progressione palla al piede',passaggi:'Volume dei passaggi',fisico:'Attività fisica',duelli:'Duelli',precisione:'Precisione dei passaggi',controlli:'Controlli sbagliati',spreco_xg:'Occasioni non concretizzate',dribbling:'Dribbling falliti'};
  if(involvement.total!=null)html+='<h4>Coinvolgimento nel gioco</h4>'+ui.table(['Componente','Contributo prima dei minuti'],Object.entries(involvement.components||{}).map(([k,v])=>[esc(componentLabels[k]||k),esc(number(v,3))]))+'<p class="hint">Totale limitato a ±0,40; fascia neutra ±20% rispetto al ruolo. Il bonus sul volume dei passaggi richiede una precisione sufficiente. Attività fisica: solo bonus fino a +0,05. Riferimenti provvisori fissati sulla giornata 12 della stagione 2026–2027; i gruppi insufficienti usano il ruolo più ampio.</p>';
  if(extra.total<0)html+='<h4>Dettaglio dei malus aggiuntivi</h4>'+ui.table(['Componente','Differenza rispetto al contributo base'],Object.entries(extra.components||{}).filter(([,v])=>v<0).map(([k,v])=>[esc(componentLabels[k]||k),esc(number(v,3))]))+'<p class="hint">Somma delle sole differenze negative, massimo −0,60 prima del fattore minuti e del limite statistico complessivo. I controlli sbagliati restano valutati anche in presenza di episodi speciali.</p>';
  const limits=b.limiti||{},sterility=b.sterilita||{},keeper=b.portiere||{},presence=b.presenza_in_campo||{};
  html+=`<h4>Correzioni e soglie per ruolo</h4>${ui.cards([['Gol subiti in campo',b.gol_subiti_in_campo],['Soglia',limits.soglia],['Prima delle soglie',limits.prima],['Dopo le soglie',limits.dopo],['Fattore contributi positivi',sterility.riduzione_positivi],['Percentuale parate',keeper.save_percentage==null?null:number(100*keeper.save_percentage,1)+'%']])}<p class="hint">${limits.tipo==='attenuato'?'Oltre la soglia viene mantenuto il 25% dell’eccesso, fino a mezzo punto aggiuntivo.':limits.tipo==='rigido'?'Tetto massimo per ruolo applicato.':'Nessuna soglia attiva con i dati disponibili.'} ${b.delta_manuale?'Le correzioni manuali si applicano dopo le soglie statistiche, entro la scala 3–10.':'Le soglie descritte si riferiscono alla componente statistica.'} Il taglio per sterilità riduce solo i contributi positivi; i malus restano interi.</p>`;
  if(presence.reason)html+=`<p class="hint">Presenza: ${esc(({formazione_e_cronologia:'ricostruita da formazione ed eventi',nessun_gol_avversario:'nessun gol avversario nella partita',gol_al_confine_della_presenza:'gol nello stesso minuto di ingresso o uscita: dato incerto',presenza_non_documentata:'intervallo in campo non ricostruibile'})[presence.reason]||presence.reason)}.</p>`;
  if(fantasy){const f=data.fantasy_breakdown||{};html+=`<h4>Bonus e malus di FVT90</h4>${ui.table(['Voce','Contributo'],Object.entries(f.voci||{}).map(([k,v])=>[esc(labels[k]||k),esc(number(v,2))]))}<p class="hint">FVT90 = VT90 arrotondato + bonus/malus. Gol su azione +3; gol su rigore +2,5, contato una volta. ${f.mancanti?.length?'FVT90 non disponibile: mancano '+esc(f.mancanti.join(', '))+'.':''}</p>`}
  return html+'</div>';
 }
 window.VT90UI={value,number,breakdown};
 const nav=document.createElement('button');nav.className='nav';nav.dataset.view='vt90';nav.textContent='Voti Tattica90';document.querySelector('[data-view="fantacalcio"]').after(nav);
 const section=document.createElement('section');section.className='view';section.id='vt90';
 section.innerHTML=`<article class="panel vt90-intro"><p class="eyebrow">VALUTAZIONI TATTICA90</p><h2>La prestazione, misurata</h2><p>VT90 valuta le statistiche individuali e gli eventi della partita. FVT90 aggiunge i bonus e malus al VT90. Il calcolo è indipendente dai voti editoriali di Diretta e API-Football.</p><details><summary>Regolamento e lettura dei dati</summary><p>Base 6,00 · S.V. sotto 15 minuti senza eventi decisivi · nessun premio per vittoria o penalità per sconfitta. Il contesto del gol modifica il suo contributo individuale; i gol subiti durante la presenza in campo intervengono nelle soglie per ruolo. I voti sono arrotondati al decimo. Parate con rendimenti decrescenti; attacco senza bonus con pesi e tetti dedicati; soglie attenuate per difensori e centrocampisti. I voti editoriali sono disponibili come confronto nelle statistiche.</p><p>Quando disponibili, le statistiche avanzate sostituiscono i contributi di tiro, creazione, distribuzione, difesa e duelli entro limiti dedicati. Progressione e controllo del pallone hanno contributi contenuti. Per ciascun blocco incompleto resta il modello BASE. Il coinvolgimento aggiunge fino a ±0,40 in base a progressione e volume dei passaggi per ruolo; il bonus fisico arriva a +0,05. Riferimenti provvisori fissi sulla giornata 12 del 2026–2027, fascia neutra ±20%, almeno 30 minuti e fonti coerenti. I malus individuali aggiuntivi hanno un tetto complessivo di −0,60. Tutti questi contributi restano soggetti ai limiti statistici e al fattore minuti. Le regole portiere restano invariate.</p><p>FVT90: +3 gol su azione, +2,5 rigore segnato, +1 assist, +3 rigore parato, −0,5 ammonizione, −1 espulsione, −3 rigore sbagliato, −2 autogol, −1 gol subito dal portiere. Se mancano contatori necessari, FVT90 resta non disponibile.</p><p>Le medie usano solo le partite con il relativo voto. Copertura indica la quota dei pesi statistici documentata: non è una probabilità di correttezza.</p></details></article><article class="panel"><div class="football-filters"><label>Vista<select id="vt90-mode"><option value="matches">Voti della giornata</option><option value="season">Statistiche stagionali</option></select></label><label id="vt90-round-field" hidden>Giornata<select id="vt90-round"></select></label><label>Squadra<select id="vt90-team"><option value="">Tutte le squadre</option></select></label><label>Ruolo<select id="vt90-role"><option value="">Tutti i ruoli</option><option value="goalkeeper">Portieri</option><option value="defender">Difensori</option><option value="midfielder">Centrocampisti</option><option value="forward">Attaccanti</option></select></label><label>Calciatore<input id="vt90-player" placeholder="Cerca un nome" maxlength="100"></label></div><div class="action-row vt90-export-actions"><button type="button" class="primary" id="vt90-export-xlsx" hidden>Scarica Excel · file voti</button><button type="button" class="secondary" id="vt90-export-csv">Scarica CSV · dati completi</button></div><p class="hint" id="vt90-export-help"></p><button type="button" class="secondary" id="vt90-refresh">Aggiorna elenco</button><p class="hint" id="vt90-refresh-status" role="status" hidden></p><p class="hint" id="vt90-meta" role="status"></p></article><article class="panel table-scroll"><div id="vt90-table"></div></article><article id="vt90-breakdown" class="panel" hidden></article>`;
 document.querySelector('main').append(section);let loadedSeason=null,catalogueSeason=null,refreshTimer=null,sort={field:'vt90',order:'desc'},detailSeq=0;
 const pager=new ServerPagination($('#vt90-table'),'vt90-pagination',()=>load(),'Pagine dei voti Tattica90');
 function params(){const p=new URLSearchParams({season:state.season,mode:$('#vt90-mode').value});for(const field of ['team','role','player'])if($('#vt90-'+field).value.trim())p.set(field,$('#vt90-'+field).value.trim());if($('#vt90-mode').value==='matches'&&$('#vt90-round').value)p.set('round',$('#vt90-round').value);return p}
 function syncMode(){
  const matches=$('#vt90-mode').value==='matches';
  for(const id of ['vt90-round-field','vt90-export-xlsx'])$('#'+id).hidden=!matches;
  $('#vt90-export-help').textContent=matches?'Excel: giornata selezionata, codici del listone e struttura del file voti. Il foglio Tattica90 contiene VT90 e FVT90. I giocatori senza codice associato sono elencati a parte. Il CSV segue la vista e i filtri. Import automatico su altri portali non verificato.':'Il CSV contiene le statistiche stagionali secondo i filtri selezionati. Per scaricare il file voti Excel di una giornata, scegli la vista “Voti della giornata”.';
 }
 syncMode();
 function snapshotInfo(data){
  clearTimeout(refreshTimer);
  const info=data.snapshot||{},target=$('#vt90-refresh-status');
  const preview=data.publication_mode==='admin_preview';
  target.hidden=!preview&&!info.is_stale&&!info.message;
  const when=info.calculated_at?new Date(info.calculated_at).toLocaleString('it-IT'):'';
  target.textContent=(preview?'Anteprima amministratore: voti statistici già calcolati, anche non ancora pubblicati. ':'')+
   (info.message||(info.is_stale?'Visualizzi i voti già salvati; aggiornamento in preparazione.':'Archivio VT90 disponibile.'))+(when?' Ultimo calcolo: '+when+'.':'');
  if(info.is_stale&&section.classList.contains('active'))refreshTimer=setTimeout(()=>{
   if(section.classList.contains('active')){loadedSeason=null;pager.invalidate();load()}
  },30000);
 }
 const key=()=>JSON.stringify([params().toString(),sort]);
 async function load(){
  syncMode();
  const queryKey=key(),request=pager.begin(queryKey,true,()=>key()===queryKey);$('#vt90-table').innerHTML='<p class="analysis-empty">Caricamento voti Tattica90…</p>';
  try{
   if(loadedSeason!==state.season){
    const keepFilters=catalogueSeason===state.season,oldRound=$('#vt90-round').value,oldTeam=$('#vt90-team').value;
    const catalog=await api('/api/vt90/catalogue?'+new URLSearchParams({season:state.season}),request.options);if(!request.current())return;
    $('#vt90-round').innerHTML=[...catalog.rounds].reverse().map(n=>`<option value="${n}">Giornata ${n}</option>`).join('');
    $('#vt90-team').innerHTML='<option value="">Tutte le squadre</option>'+catalog.teams.map(t=>`<option value="${esc(t)}">${esc(t)}</option>`).join('');
    if(keepFilters){
     if([...$('#vt90-round').options].some(o=>o.value===oldRound))$('#vt90-round').value=oldRound;
     if([...$('#vt90-team').options].some(o=>o.value===oldTeam))$('#vt90-team').value=oldTeam;
    }
    loadedSeason=catalogueSeason=state.season;snapshotInfo(catalog);
    // Catalogue initialization changes the round in the first match query.
    pager.invalidate();return load()
   }
   const p=params();pager.params(p);p.set('sort_by',sort.field);p.set('order',sort.order);
   const data=await api('/api/vt90/ratings?'+p,request.options);const rows=pager.accept(data,request);if(rows===null)return;snapshotInfo(data);
   const seasonal=$('#vt90-mode').value==='season';
   const columns=[['Calciatore','player',(v,r)=>`<a class="player-link" data-player-id="${Number(r.player_id)}">${esc(v)}</a>`],['Squadra','team'],['Ruolo','classic_role',v=>esc(String(v||'—').toUpperCase())],
    [seasonal?'Media VT90':'VT90','vt90',value],
    [seasonal?'Media FVT90':'FVT90','fvt90',value],
    ...(seasonal?[['PG','matches'],['PV VT90','vt90_sample_size'],['PV FVT90','fvt90_sample_size']]:[['Minuti','minutes']]),
    ['Gol','gol_totali',(v,r)=>esc(seasonal?v??'—':r.inputs?.gol_totali??'—')],['Assist','assist_totali',(v,r)=>esc(seasonal?v??'—':r.inputs?.assist_totali??'—')],
    ['Copertura','coverage',v=>esc(number(v*100,0))+'%'],...(!seasonal?[['Calcolo','match_id',(v,r)=>`<button type="button" class="secondary vt90-explain" data-vt90-match="${Number(v)}" data-vt90-player="${Number(r.player_id)}">Dettagli</button>`]]:[])];
   $('#vt90-table').innerHTML=rows.length?table(rows,columns):'<p class="analysis-empty">Nessun voto disponibile con questi filtri.</p>';bindPlayerLinks();
   pager.bindSorts($('#vt90-table'),columns,[sort],(field,order)=>{sort={field,order};pager.invalidate();load()},['player','team','vt90','fvt90','minutes','coverage','matches']);
   $('#vt90-meta').textContent=`${data.total} calciatori / presenze · ${data.rated} con VT90. Clicca il nome per la scheda del calciatore.`;
   section.querySelectorAll('.vt90-explain').forEach(button=>button.onclick=()=>explain(Number(button.dataset.vt90Player),Number(button.dataset.vt90Match)));
  }catch(error){if(pager.fail(error,request))$('#vt90-table').innerHTML=`<p class="analysis-empty">${esc(error.message)}</p>`}
 }
 async function explain(player,match){const token=++detailSeq,target=$('#vt90-breakdown');target.hidden=false;target.innerHTML='<p>Caricamento dettaglio…</p>';try{const data=await api(`/api/vt90/players/${player}/matches/${match}?`+new URLSearchParams({season:state.season}));if(token!==detailSeq)return;target.innerHTML=`<button type="button" class="secondary" id="vt90-close-detail">Chiudi dettaglio</button>`+(data.is_stale?'<p class="hint">Voto già salvato: aggiornamento dei dati in corso o in preparazione.</p>':'')+breakdown(data,true);$('#vt90-close-detail').onclick=()=>{detailSeq++;target.hidden=true};target.scrollIntoView({behavior:'smooth',block:'start'})}catch(error){if(token===detailSeq)target.innerHTML=`<p class="hint">${esc(error.message)}</p>`}}
 async function download(format){if(format==='xlsx'&&$('#vt90-mode').value!=='matches'){toast('Seleziona la vista Voti della giornata per scaricare il file Excel.');return}const button=$('#vt90-export-'+format),p=params();p.set('format',format);if(format==='xlsx'){p.set('version','pure');p.set('mode','matches');p.set('round',$('#vt90-round').value)}button.disabled=true;try{const response=await fetch('/api/vt90/export?'+p);if(response.status!==200){const error=await response.json();throw new Error(typeof error.detail==='string'?error.detail:error.detail?.message||'File non ancora disponibile. Riprova fra qualche secondo.')}const blob=await response.blob(),url=URL.createObjectURL(blob),anchor=document.createElement('a');anchor.href=url;anchor.download=response.headers.get('Content-Disposition')?.match(/filename="([^"]+)"/)?.[1]||'Voti_Tattica90.'+format;anchor.click();setTimeout(()=>URL.revokeObjectURL(url),1000);toast('File voti Tattica90 scaricato')}catch(error){toast(error.message)}finally{button.disabled=false}}
 const refresh=()=>{syncMode();detailSeq++;$('#vt90-breakdown').hidden=true;pager.invalidate();load()};
 for(const id of ['mode','round','team','role'])$('#vt90-'+id).onchange=refresh;
 let timer;$('#vt90-player').oninput=()=>{clearTimeout(timer);timer=setTimeout(refresh,300)};
 $('#vt90-refresh').onclick=()=>{loadedSeason=null;pager.invalidate();load()};
 $('#vt90-export-xlsx').onclick=()=>download('xlsx');$('#vt90-export-csv').onclick=()=>download('csv');
 document.addEventListener('vt90-votes-updated',()=>{if(section.classList.contains('active'))refresh()});
 const baseShowView=showView;showView=function(id){baseShowView(id);if(id==='vt90'){$('#page-title').textContent='Voti Tattica90';load()}};nav.onclick=()=>showView('vt90');
 document.addEventListener('change',event=>{if(event.target.matches('#season')){loadedSeason=null;pager.invalidate()}},true);
 document.addEventListener('change',event=>{
  if(event.target.matches('#season')&&section.classList.contains('active'))load();
 });

})();
