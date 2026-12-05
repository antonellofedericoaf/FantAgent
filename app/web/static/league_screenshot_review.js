/* OCR review stays explicit: fantasy votes alone do not determine base votes. */
(() => {
 'use strict';
 window.createScreenshotReview=function(root,hooks){
  const esc=window.LeagueSimulatorUI.esc;
  const panel=document.createElement('section');panel.className='ocr-review';panel.hidden=true;panel.id='sim-image-review';
  root.querySelector('#sim-controls').before(panel);
  let current=null,preview=null,matchedSignature=null,proposals={};
  const query=selector=>panel.querySelector(selector);
  const json=(path,data)=>api(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
  const endpoint=()=>'/api/league-simulator/'+hooks.importId();
  function value(input){
   if(input.value.trim()==='')return null;
   if(!input.checkValidity()||!Number.isFinite(Number(input.value)))throw new Error('Controlla i numeri nella revisione dello screenshot.');
   return Number(input.value);
  }
  const input=(field,content,label,min,max)=>'<input type="number" step="0.01" min="'+min+'" max="'+max+'" data-ocr-field="'+field+'" aria-label="'+esc(label)+'" value="'+(content==null?'':esc(content))+'">';
  function rowMarkup(player,side,index){
   const bonusMode=player.vote==null||player.vote_origin==='derived_from_confirmed_bonus';
   const basis=bonusMode?player.confirmed_bonus:player.vote;
   const key='0-'+side+'-'+index;
   const off=player.appearance==='sv';
   return '<tr data-ocr-row data-side="'+side+'" data-key="'+key+'">'+
    '<td><select data-ocr-field="bench" aria-label="Titolare o panchina '+esc(player.name)+'"><option value="false" '+(!player.bench?'selected':'')+'>Titolare</option><option value="true" '+(player.bench?'selected':'')+'>Panchina</option></select></td>'+
    '<td><select data-ocr-field="role" aria-label="Ruolo '+esc(player.name)+'"><option value="">Scegli</option>'+['P','D','C','A'].map(role=>'<option '+(player.role===role?'selected':'')+'>'+role+'</option>').join('')+'</select></td>'+
    '<td><input type="text" maxlength="120" data-ocr-field="name" aria-label="Nome letto" value="'+esc(player.name)+'"><small>'+esc((player.ocr_notes||[]).join(' '))+'</small></td>'+
    '<td><select data-ocr-field="appearance" aria-label="Stato '+esc(player.name)+'"><option value="unknown" '+(player.appearance==='unknown'?'selected':'')+'>Da verificare</option><option value="played" '+(player.appearance==='played'?'selected':'')+'>Con voto</option><option value="sv" '+(off?'selected':'')+'>S.V.</option></select></td>'+
    '<td>'+input('fantasy_vote',player.fantasy_vote,'Fantavoto '+player.name,-20,40)+'</td>'+
    '<td><div class="ocr-basis-controls"><select data-ocr-field="basis" aria-label="Bonus oppure voto base '+esc(player.name)+'"><option value="bonus" '+(bonusMode?'selected':'')+'>Bonus</option><option value="vote" '+(!bonusMode?'selected':'')+'>Voto base</option></select>'+
    input('basis_value',basis,'Bonus o voto base '+player.name,bonusMode?-20:0,bonusMode?20:10)+'</div><small data-derived></small><div data-ocr-hint></div></td>'+
    '<td data-ocr-matching><small>Disponibile dopo Verifica calciatori</small></td>'+
    '<td><button type="button" class="secondary" data-ocr-remove aria-label="Rimuovi '+esc(player.name)+'">×</button></td></tr>';
  }
  function render(review){
   current=review;proposals={};
   const fixture=review.fixture;
   panel.hidden=false;
   panel.innerHTML='<h3>Rivedi lo screenshot</h3><p>Correggi ciò che è stato letto. Se vedi solo il fantavoto (FV), indica il bonus della tua lega oppure il voto base: uno non si può ricavare senza l’altro.</p>'+
    '<details class="ocr-original"><summary>Mostra lo screenshot originale</summary>'+(preview?'<a href="'+esc(preview)+'" target="_blank" rel="noopener">Apri a grandezza originale ↗</a><img alt="Screenshot caricato, conservato solo in questa pagina" src="'+esc(preview)+'">':'<p>L’immagine originale non è conservata sul server.</p>')+'</details>'+
    '<ul class="hint">'+(review.ocr.warnings||[]).map(w=>'<li>'+esc(w)+'</li>').join('')+'</ul>'+
    '<div class="sim-fields"><label>Gol originali · casa'+input('home_score',fixture.original_score?.[0],'Gol originali casa',0,99)+'</label><label>Gol originali · ospite'+input('away_score',fixture.original_score?.[1],'Gol originali ospite',0,99)+'</label></div>'+
    ['home','away'].map(side=>{
     const team=fixture[side],title=side==='home'?'Squadra di casa':'Squadra ospite';
     return '<div class="ocr-team" data-ocr-team="'+side+'"><h3>'+title+'</h3><div class="sim-fields"><label>Nome squadra<input maxlength="120" data-team-field="name" value="'+esc(team.name)+'"></label><label>Modulo<input maxlength="5" placeholder="3-4-3" data-team-field="formation" value="'+esc(team.formation)+'"></label><label>Totale originale<input type="number" step="0.01" min="-100" max="500" data-team-field="total" value="'+(team.total==null?'':esc(team.total))+'"></label></div><div class="table-scroll"><table class="ocr-table"><thead><tr><th>Lista</th><th>Ruolo</th><th>Nome letto</th><th>Stato</th><th>FV</th><th>Bonus o voto base</th><th>Calciatore associato</th><th></th></tr></thead><tbody>'+team.players.map((p,i)=>rowMarkup(p,side,i)).join('')+'</tbody></table></div><button class="secondary" type="button" data-ocr-add="'+side+'">Aggiungi calciatore mancante</button></div>';
    }).join('')+
    '<div class="access-actions"><button type="button" class="secondary" id="ocr-refresh-hints">Aggiorna proposte bonus</button><button type="button" class="secondary" id="ocr-apply-hints">Usa le proposte nelle celle vuote</button><button type="button" class="secondary" id="ocr-reload">Ricarica revisione salvata</button></div>'+
    '<p class="hint">Le proposte bonus provengono dai dati e dalle regole standard VT90, non dall’immagine. Controlla differenze della tua lega: rigori, assist e porta inviolata. Non sono applicate automaticamente.</p>'+
    '<label class="sim-check"><input id="ocr-confirm" type="checkbox">Ho verificato squadre, titolari, panchine, abbinamenti, fantavoti e bonus della mia lega.</label>';
   panel.querySelectorAll('[data-ocr-row]').forEach(updateRow);
  }
  function read(){
   const hs=value(query('[data-ocr-field="home_score"]')),as=value(query('[data-ocr-field="away_score"]'));
   if((hs==null)!==(as==null))throw new Error('Inserisci entrambi i gol originali, oppure lascia entrambi vuoti.');
   const result={...hooks.selection(),revision:current.ocr.revision,confirmed:false,max_substitutions:Number(root.querySelector('#sim-subs').value),original_score:hs==null?null:[hs,as]};
   delete result.match_index;
   for(const side of ['home','away']){
    const team=query('[data-ocr-team="'+side+'"]'),field=name=>team.querySelector('[data-team-field="'+name+'"]');
    result[side]={name:field('name').value.trim(),formation:field('formation').value.trim(),total:value(field('total')),
     players:[...team.querySelectorAll('[data-ocr-row]')].map(row=>{
      const f=name=>row.querySelector('[data-ocr-field="'+name+'"]'),basis=f('basis').value,bv=value(f('basis_value'));
      return {name:f('name').value.trim(),role:f('role').value||null,bench:f('bench').value==='true',appearance:f('appearance').value,
              fantasy_vote:value(f('fantasy_vote')),vote:basis==='vote'?bv:null,confirmed_bonus:basis==='bonus'?bv:null};
     })};
   }
   return result;
  }
  const signature=payload=>JSON.stringify(['home','away'].map(side=>payload[side].players.map(p=>[p.name,p.role,p.bench])));
  function changed(){
   query('#ocr-confirm').checked=false;hooks.invalidate();
  }
  function updateRow(row){
   const f=name=>row.querySelector('[data-ocr-field="'+name+'"]'),off=f('appearance').value==='sv';
   f('fantasy_vote').disabled=off;f('basis_value').disabled=off;f('basis').disabled=off;
   const bonusMode=f('basis').value==='bonus';
   f('basis_value').min=bonusMode?'-20':'0';f('basis_value').max=bonusMode?'20':'10';
   const fv=f('fantasy_vote').value,bv=f('basis_value').value;
   row.querySelector('[data-derived]').textContent=!off&&fv!==''&&bv!==''?(bonusMode?'Voto base: '+new Intl.NumberFormat('it-IT',{maximumFractionDigits:2}).format(Number(fv)-Number(bv)):'Bonus: '+new Intl.NumberFormat('it-IT',{maximumFractionDigits:2}).format(Number(fv)-Number(bv))):'';
   row.classList.toggle('ocr-unknown',f('appearance').value==='unknown');
  }
  async function save(confirmed){
   const payload=read();payload.confirmed=confirmed;
   const response=await json(endpoint()+'/image-review',payload);
   current=response;
   return response;
  }
  function paintHints(){
   panel.querySelectorAll('[data-ocr-row]').forEach(row=>{
    const host=row.querySelector('[data-ocr-hint]'),hint=proposals[row.dataset.key];
    host.replaceChildren();
    if(!hint)return;
    const small=document.createElement('small');small.textContent='Proposta VT90 '+(hint.bonus>=0?'+':'')+hint.bonus;small.title=hint.name;host.append(small);
    const button=document.createElement('button');button.type='button';button.className='secondary';button.textContent='Usa';button.setAttribute('aria-label','Usa proposta bonus VT90 per '+hint.name);button.dataset.ocrProposal=row.dataset.key;host.append(button);
   });
  }
  function apply(row,hint){
   row.querySelector('[data-ocr-field="basis"]').value='bonus';
   row.querySelector('[data-ocr-field="basis_value"]').value=hint.bonus;updateRow(row);
  }
  async function hints(){
   if(!matchedSignature||signature(read())!==matchedSignature)throw new Error('Premi prima Verifica calciatori dopo le correzioni ai nomi o ai ruoli.');
   const body=hooks.options();
   const response=await json(endpoint()+'/bonus-hints',body);
   proposals=response.proposals;paintHints();
   hooks.say(Object.keys(proposals).length?'Proposte pronte: controllale e applicale solo se corrispondono ai bonus della tua lega.':'Nessuna proposta disponibile per questi abbinamenti. Inserisci il bonus della lega oppure il voto base.');
  }
  panel.addEventListener('change',event=>{
   if(event.target.id==='ocr-confirm'){if(!event.target.checked)hooks.invalidate();return;}
   const row=event.target.closest('[data-ocr-row]');
   if(row){
    if(event.target.dataset.ocrField==='basis')row.querySelector('[data-ocr-field="basis_value"]').value='';
    if(event.target.dataset.ocrField==='appearance'&&event.target.value==='sv'){
     row.querySelector('[data-ocr-field="fantasy_vote"]').value='';
     row.querySelector('[data-ocr-field="basis_value"]').value='';
    }
    if(event.target.matches('[data-sim-player]')){delete proposals[row.dataset.key];paintHints();}
    updateRow(row);
   }
   changed();
  });
  panel.addEventListener('input',event=>{if(event.target.matches('input')&&event.target.id!=='ocr-confirm')changed();});
  panel.addEventListener('click',event=>{
   const remove=event.target.closest('[data-ocr-remove]'),add=event.target.closest('[data-ocr-add]'),proposal=event.target.closest('[data-ocr-proposal]');
   if(remove){remove.closest('tr').remove();changed();}
   if(add){
    const body=query('[data-ocr-team="'+add.dataset.ocrAdd+'"] tbody');
    if(body.rows.length>=40){hooks.say('Massimo 40 calciatori per squadra.');return;}
    body.insertAdjacentHTML('beforeend',rowMarkup({name:'',role:null,bench:true,appearance:'unknown',vote:null,fantasy_vote:null},add.dataset.ocrAdd,body.rows.length));
    changed();
   }
   if(proposal){
    const row=proposal.closest('tr'),hint=proposals[proposal.dataset.ocrProposal];
    if(hint&&row.querySelector('[data-ocr-field="appearance"]').value==='played'){apply(row,hint);changed();}
   }
   if(event.target.id==='ocr-refresh-hints')hooks.run(hints);
   if(event.target.id==='ocr-apply-hints'){
    panel.querySelectorAll('[data-ocr-row]').forEach(row=>{
     if(row.querySelector('[data-ocr-field="appearance"]').value==='played'&&row.querySelector('[data-ocr-field="basis_value"]').value===''&&proposals[row.dataset.key])apply(row,proposals[row.dataset.key]);
    });changed();hooks.say('Proposte inserite nelle celle vuote. Rileggile e conferma la revisione.');
   }
   if(event.target.id==='ocr-reload')hooks.run(async()=>{
    const response=await api(endpoint()+'/image-review');render(response);matchedSignature=null;hooks.invalidate();
    hooks.say('Revisione ricaricata. Verifica di nuovo i calciatori.');
   });
  });
  return {
   get active(){return !!current;},
   load(data,file){
    if(preview)URL.revokeObjectURL(preview);preview=null;current=null;matchedSignature=null;proposals={};panel.replaceChildren();panel.hidden=true;
    if(data.image_review){preview=URL.createObjectURL(file);render(data.image_review);}
   },
   async beforePrepare(){
    if(!current)return;
    const response=await save(false);render(response);matchedSignature=signature(read());
   },
   async attach(prepared,candidates,assignments,label){
    if(!current)return;
    const byId=new Map(candidates.map(c=>[c.id,c]));
    panel.querySelectorAll('[data-ocr-row]').forEach(row=>{
     const key=row.dataset.key,player=prepared.players.find(p=>p.key===key),input=document.createElement('input');
     input.dataset.simPlayer=key;input.setAttribute('aria-label','Associa '+(player?.name||'calciatore'));
     input.setAttribute('list','sim-candidates-'+row.querySelector('[data-ocr-field="role"]').value);input.autocomplete='off';
     input.value=byId.has(assignments[key])?label(byId.get(assignments[key])):'';
     const cell=row.querySelector('[data-ocr-matching]');cell.replaceChildren(input);
    });
    await hints();
   },
   async beforeCalculate(){
    if(!current)return;
    if(signature(read())!==matchedSignature)throw new Error('Hai cambiato nomi, ruoli o titolari/panchina: premi di nuovo Verifica calciatori.');
    if(!query('#ocr-confirm').checked)throw new Error('Rileggi i dati e spunta la conferma della revisione dello screenshot.');
    await save(true);
   }
  };
 };
})();
