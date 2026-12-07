(() => {
const it={
 statisticsSite:'Statistiche Tattica90 ↗',language:'Lingua',login:'Accedi',account:'Il mio account',logout:'Esci',allCompetitions:'← Tutti i campionati',season:'Stagione',
 kicker:'IL TUO GIOCO, IL TUO CAMPIONATO',headline:'Tre campionati.<br>Un solo T90 Leagues.',intro:'Scegli dove giocare. Le tue leghe, la formazione e i risultati, in uno spazio dedicato al fantacalcio.',
 oneAccount:'Un unico account Tattica90',separateSquads:'Campionati e rose separati',vt90Engine:'Voti statistici VT90',enter:'Entra nel campionato →',demoEnter:'Prova la demo →',real:'Leghe reali',demo:'Demo navigabile',countryIt:'Italia',countryEn:'Inghilterra',countryEs:'Spagna',
 realDescription:'Le tue leghe esistenti, con lo stesso account e gli stessi dati.',demoDescription:'Esplora il gioco con squadre e calciatori dimostrativi.',leagues:'Le mie leghe',overview:'Il mio fantacalcio',rosters:'Rose e partecipanti',lineup:'Formazione',standings:'Classifica',calendar:'Calendario e risultati',market:'Rosa e cambi',settings:'Gestione lega',
 realNotice:'Le leghe Serie A sono condivise con Tattica90: ciò che salvi qui è visibile anche nell’app attuale.',demoNotice:'Modalità demo: dati dimostrativi. Le prove restano in questo browser e non modificano le tue leghe reali.',
 authRequired:'Accedi con il tuo account Tattica90 per aprire le leghe reali.',chooseLeague:'Apri una lega prima di scegliere questa sezione.',loading:'Caricamento…',loadFailed:'Caricamento non riuscito.',retry:'Riprova',realWorkspace:'Le tue leghe Serie A',
 newDemo:'Crea una lega demo',reset:'Ripristina demo',saved:'Salvato nella demo di questo browser.',resetConfirm:'Ripristinare solo questa demo? Le leghe reali restano invariate.',
 name:'Nome',budget:'Budget iniziale',teams:'Squadre',mode:'Gestione rose',exclusive:'Rose esclusive / asta',listone:'Lega a listone',save:'Salva',create:'Crea',
 lastMatch:'Confronto dimostrativo',sampleVotes:'Voti di esempio',round:'Giornata',position:'Posizione',rosterCount:'calciatori in rosa',team:'Squadra',points:'Punti',total:'Totale',
 player:'Calciatore',role:'Ruolo',price:'Crediti',yourTeam:'La tua squadra',assigned:'Assegnata',unassigned:'Da assegnare',assign:'Assegna a te',unassign:'Rimuovi associazione',
 importRosters:'Importa rose nella demo',readFile:'Leggi XLSX / CSV',importHint:'Il file viene letto senza creare leghe o rose reali. 25 calciatori per squadra.',
 generateCalendar:'Genera calendario demo',openScore:'Apri tabellino',calculate:'Calcola con il motore T90',calculationHint:'Il motore usa voti e bonus dimostrativi; non pubblica voti ufficiali.',
 formation:'Modulo',bench:'Panchina ordinata',pool:'La tua rosa',select:'Scegli',remove:'Rimuovi',close:'Chiudi',used:'Già schierato',empty:'Slot libero',saveLineup:'Salva formazione demo',recommend:'Completa 11',validLineup:'Servono 11 titolari e 14 riserve distinte nel modulo scelto.',
 replace:'Sostituisci',marketHint:'Cambi demo a listone: i calciatori possono appartenere a più squadre. Nessun acquisto reale.',marketExclusive:'Il mercato a listone è disponibile solo nelle leghe a listone.',
 weeklyLimit:'Cambi settimanali',usedChanges:'Cambi utilizzati',balance:'Crediti residui',search:'Cerca calciatore',outgoing:'Calciatore da sostituire',incoming:'Calciatore da acquistare',
 goal:'Bonus gol',assist:'Bonus assist',yellow:'Malus giallo',red:'Malus rosso',clean:'Porta inviolata',maxSubs:'Sostituzioni massime',goalThreshold:'Soglia primo gol',interval:'Intervallo gol',
 list:'Elenco',pitch:'In campo',starter:'Titolari',substitutions:'Sostituzioni',fv:'FV',calculateFirst:'Calcola il confronto demo per mostrare voti e sostituzioni.',sessionError:'Accesso non disponibile. Puoi comunque esplorare le demo.',
 open:'Apri',demoName:'La mia lega demo',signInForCalculation:'Accedi per provare il calcolo condiviso.',noMatch:'Nessun calciatore corrispondente.',badBudget:'Crediti insufficienti.',changesExhausted:'Limite dei cambi demo raggiunto.',sameRole:'La sostituzione deve rispettare il ruolo.',credits:'crediti'
};
const en={
 statisticsSite:'Tattica90 statistics ↗',language:'Language',login:'Sign in',account:'My account',logout:'Sign out',allCompetitions:'← All competitions',season:'Season',
 kicker:'YOUR GAME, YOUR COMPETITION',headline:'Three competitions.<br>One T90 Leagues.',intro:'Choose where to play. Your leagues, line-ups and results, in a space dedicated to fantasy football.',
 oneAccount:'One Tattica90 account',separateSquads:'Separate competitions and squads',vt90Engine:'Statistical VT90 ratings',enter:'Enter competition →',demoEnter:'Try the demo →',real:'Real leagues',demo:'Interactive demo',countryIt:'Italy',countryEn:'England',countryEs:'Spain',
 realDescription:'Your existing leagues, with the same account and data.',demoDescription:'Explore the game with sample teams and players.',leagues:'My leagues',overview:'My fantasy football',rosters:'Squads and participants',lineup:'Line-up',standings:'Standings',calendar:'Fixtures and results',market:'Squad and transfers',settings:'League settings',
 realNotice:'Serie A leagues are shared with Tattica90: changes saved here also appear in the existing app.',demoNotice:'Demo mode: sample data. Changes stay in this browser and never affect your real leagues.',
 authRequired:'Sign in with your Tattica90 account to open real leagues.',chooseLeague:'Open a league before choosing this section.',loading:'Loading…',loadFailed:'Unable to load.',retry:'Retry',realWorkspace:'Your Serie A leagues',
 newDemo:'Create a demo league',reset:'Reset demo',saved:'Saved in this browser’s demo.',resetConfirm:'Reset this demo only? Real leagues remain unchanged.',
 name:'Name',budget:'Initial budget',teams:'Teams',mode:'Squad mode',exclusive:'Exclusive squads / auction',listone:'Shared player pool',save:'Save',create:'Create',lastMatch:'Sample match-up',sampleVotes:'Sample ratings',round:'Matchday',
 position:'Position',rosterCount:'squad players',team:'Team',points:'Points',total:'Total',player:'Player',role:'Role',price:'Credits',yourTeam:'Your team',assigned:'Assigned',unassigned:'Unassigned',assign:'Assign to you',unassign:'Remove assignment',
 importRosters:'Import demo squads',readFile:'Read XLSX / CSV',importHint:'Files are read without creating real leagues or squads. 25 players per team.',generateCalendar:'Generate demo fixtures',openScore:'View scorecard',calculate:'Calculate with the T90 engine',calculationHint:'The engine uses sample ratings and bonuses; no official ratings are published.',
 formation:'Formation',bench:'Ordered bench',pool:'Your squad',select:'Select',remove:'Remove',close:'Close',used:'Already selected',empty:'Empty slot',saveLineup:'Save demo line-up',recommend:'Complete starting eleven',validLineup:'Choose 11 starters and 14 distinct substitutes matching the formation.',
 replace:'Replace',marketHint:'Demo transfers from a shared player pool: players may belong to multiple teams. No real purchases.',marketExclusive:'Shared pool transfers are available only in shared pool leagues.',
 weeklyLimit:'Weekly transfer limit',usedChanges:'Transfers used',balance:'Credits remaining',search:'Search player',outgoing:'Outgoing player',incoming:'Incoming player',
 goal:'Goal bonus',assist:'Assist bonus',yellow:'Yellow card penalty',red:'Red card penalty',clean:'Clean sheet',maxSubs:'Maximum substitutions',goalThreshold:'First goal threshold',interval:'Goal interval',
 list:'List',pitch:'On the pitch',starter:'Starting eleven',substitutions:'Substitutions',fv:'FV',calculateFirst:'Calculate the demo match-up to show ratings and substitutions.',sessionError:'Sign-in unavailable. You can still explore the demos.',
 open:'Open',demoName:'My demo league',signInForCalculation:'Sign in to try the shared scoring engine.',noMatch:'No matching players.',badBudget:'Insufficient credits.',changesExhausted:'Demo transfer limit reached.',sameRole:'The replacement must have the same role.',credits:'credits'
};
const es={
 statisticsSite:'Estadísticas Tattica90 ↗',language:'Idioma',login:'Entrar',account:'Mi cuenta',logout:'Salir',allCompetitions:'← Todos los campeonatos',season:'Temporada',
 kicker:'TU JUEGO, TU CAMPEONATO',headline:'Tres campeonatos.<br>Un solo T90 Leagues.',intro:'Elige dónde jugar. Tus ligas, alineaciones y resultados, en un espacio dedicado al fútbol fantasy.',
 oneAccount:'Una sola cuenta Tattica90',separateSquads:'Campeonatos y plantillas separados',vt90Engine:'Notas estadísticas VT90',enter:'Entrar al campeonato →',demoEnter:'Probar la demo →',real:'Ligas reales',demo:'Demo interactiva',countryIt:'Italia',countryEn:'Inglaterra',countryEs:'España',
 realDescription:'Tus ligas existentes, con la misma cuenta y los mismos datos.',demoDescription:'Explora el juego con equipos y jugadores de ejemplo.',leagues:'Mis ligas',overview:'Mi fútbol fantasy',rosters:'Plantillas y participantes',lineup:'Alineación',standings:'Clasificación',calendar:'Calendario y resultados',market:'Plantilla y cambios',settings:'Gestión de liga',
 realNotice:'Las ligas de Serie A se comparten con Tattica90: los cambios también aparecen en la aplicación actual.',demoNotice:'Modo demo: datos de ejemplo. Las pruebas permanecen en este navegador y no modifican tus ligas reales.',
 authRequired:'Accede con tu cuenta Tattica90 para abrir las ligas reales.',chooseLeague:'Abre una liga antes de elegir esta sección.',loading:'Cargando…',loadFailed:'No se pudo cargar.',retry:'Reintentar',realWorkspace:'Tus ligas de Serie A',
 newDemo:'Crear una liga demo',reset:'Restablecer demo',saved:'Guardado en la demo de este navegador.',resetConfirm:'¿Restablecer solo esta demo? Las ligas reales no cambian.',
 name:'Nombre',budget:'Presupuesto inicial',teams:'Equipos',mode:'Gestión de plantillas',exclusive:'Plantillas exclusivas / subasta',listone:'Lista compartida',save:'Guardar',create:'Crear',lastMatch:'Enfrentamiento de ejemplo',sampleVotes:'Notas de ejemplo',round:'Jornada',
 position:'Posición',rosterCount:'jugadores en plantilla',team:'Equipo',points:'Puntos',total:'Total',player:'Jugador',role:'Posición',price:'Créditos',yourTeam:'Tu equipo',assigned:'Asignado',unassigned:'Sin asignar',assign:'Asignarte el equipo',unassign:'Quitar asignación',
 importRosters:'Importar plantillas demo',readFile:'Leer XLSX / CSV',importHint:'El archivo se lee sin crear ligas ni plantillas reales. 25 jugadores por equipo.',generateCalendar:'Generar calendario demo',openScore:'Ver acta',calculate:'Calcular con el motor T90',calculationHint:'El motor utiliza notas y bonus de ejemplo; no publica notas oficiales.',
 formation:'Formación',bench:'Banquillo ordenado',pool:'Tu plantilla',select:'Elegir',remove:'Quitar',close:'Cerrar',used:'Ya alineado',empty:'Puesto libre',saveLineup:'Guardar alineación demo',recommend:'Completar once',validLineup:'Selecciona 11 titulares y 14 suplentes distintos según la formación.',
 replace:'Sustituir',marketHint:'Cambios demo con lista compartida: un jugador puede pertenecer a varios equipos. Sin compras reales.',marketExclusive:'Los cambios de lista están disponibles solo en ligas con lista compartida.',
 weeklyLimit:'Cambios semanales',usedChanges:'Cambios utilizados',balance:'Créditos restantes',search:'Buscar jugador',outgoing:'Jugador saliente',incoming:'Jugador entrante',
 goal:'Bonus gol',assist:'Bonus asistencia',yellow:'Penalización amarilla',red:'Penalización roja',clean:'Portería a cero',maxSubs:'Sustituciones máximas',goalThreshold:'Umbral primer gol',interval:'Intervalo de goles',
 list:'Lista',pitch:'En el campo',starter:'Titulares',substitutions:'Sustituciones',fv:'FV',calculateFirst:'Calcula el enfrentamiento demo para mostrar notas y sustituciones.',sessionError:'Acceso no disponible. Puedes explorar las demos.',
 open:'Abrir',demoName:'Mi liga demo',signInForCalculation:'Accede para probar el motor de cálculo compartido.',noMatch:'Ningún jugador coincide.',badBudget:'Créditos insuficientes.',changesExhausted:'Límite de cambios demo alcanzado.',sameRole:'La sustitución debe respetar la posición.',credits:'créditos'
};
let locale='it';
const realLabels={'Tutte le leghe':'leagues','Le mie leghe':'leagues','Rose':'rosters','Formazione':'lineup','Classifica':'standings','Calendario':'calendar','Mercato':'market','Chiudi':'close','Salva':'save','Crea lega':'create','Calciatore':'player','Squadra':'team','Ruolo':'role','Costo':'price','In campo':'pitch','Elenco':'list'};
window.T90I18n={
 t:key=>({it,en,es}[locale][key]??it[key]??key),
 get locale(){return locale},
 set(value){if(['it','en','es'].includes(value))locale=value;document.documentElement.lang=locale},
 static(){document.querySelectorAll('[data-i18n]').forEach(n=>{const value=this.t(n.dataset.i18n);if(n.dataset.i18n==='headline')n.innerHTML=value;else n.textContent=value;});},
 real(root){root.querySelectorAll('button[data-ml],button[data-lineup],th').forEach(n=>{const label=n.dataset.t90Original||(n.textContent||'').trim();if(realLabels[label]){const value=this.t(realLabels[label]);n.dataset.t90Original=label;if(n.textContent!==value)n.textContent=value}});}
};
})();
