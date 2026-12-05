"""VT90: voto individuale trasparente, indipendente da database e servizi esterni.

Il voto pubblicato VT90 usa la componente statistica indipendente. Nessun termine
premia il risultato finale della squadra. I pesi sono euristici, versionati e
ispezionabili: non sono coefficienti validati su un campione di riferimento.
Esempi eseguibili: python -m app.analysis.voto_tattica90
"""
from dataclasses import asdict, dataclass, fields, field
from math import isfinite
from app.analysis.vt90_rules import goalkeeper_terms, safeguard, calibration_weights
from typing import Any, Mapping
from app.analysis.vt90_manual_events import EventoManualeGiocatore, manual_breakdown
from app.analysis.vt90_advanced import StatisticheSofaScore,replacements

MODEL_VERSION = 'vt90_v4.2'
BASE = 6.0
RUOLI = ('PORTIERE', 'DIFENSORE', 'CENTROCAMPISTA', 'ATTACCANTE')


@dataclass(frozen=True)
class EventoRete:
    gol_fatti_prima: int | None = None
    gol_subiti_prima: int | None = None
    su_rigore: bool | None = None


@dataclass(frozen=True)
class DatiPartita:
    ruolo: str
    minuti_giocati: int | None
    lista_gol: list[EventoRete | Mapping[str, Any]] | None = None
    lista_assist: list[EventoRete | Mapping[str, Any]] | None = None
    gol_totali: int | None = None
    gol_su_rigore: int | None = None
    assist_totali: int | None = None
    rigori_procurati: int | None = None
    rigori_causati: int | None = None
    gol_subiti_in_campo: int | None = None
    ruolo_tattico: str | None = None
    eventi_manuali: list[EventoManualeGiocatore | Mapping[str, Any]] = field(default_factory=list)
    rigori_sbagliati: int | None = None
    rigori_parati: int | None = None
    autogol: int | None = None
    tiri_totali: int | None = None
    tiri_in_porta: int | None = None
    fuorigioco: int | None = None
    passaggi_totali: int | None = None
    passaggi_precisi: int | None = None
    passaggi_errati: int | None = None
    passaggi_chiave: int | None = None
    perc_precisione_passaggi: float | None = None
    dribbling_tentati: int | None = None
    dribbling_riusciti: int | None = None
    dribbling_subiti: int | None = None
    duelli_totali: int | None = None
    duelli_vinti: int | None = None
    duelli_persi: int | None = None
    perc_duelli_vinti: float | None = None
    interventi_difensivi: int | None = None
    intercetti: int | None = None
    tiri_respinti: int | None = None
    respinte_spazzate: int | None = None
    parate: int | None = None
    gol_subiti: int | None = None
    # Unione dei gol da rigore/ravvicinati: un gol non viene contato due volte.
    gol_subiti_ravvicinati_o_rigore: int | None = None
    falli_commessi: int | None = None
    falli_subiti: int | None = None
    ammonizioni: int | None = None
    espulsioni_dirette: int | None = None
    espulsioni_totali: int | None = None
    voto_api_football: float | None = None
    voto_diretta: float | None = None
    statistiche_sofascore: StatisticheSofaScore | Mapping[str, Any] | None = None
    grandi_occasioni_mancate: int | None = None
    coinvolgimento: Mapping[str, Any] | None = None


@dataclass(frozen=True)
class RisultatoVoto:
    voto_finale: float | None
    voto_algoritmo: float | None
    breakdown: dict[str, Any]

    @property
    def vt90(self) -> float | None:
        return round(self.voto_algoritmo, 1) if self.voto_algoritmo is not None else None

    @property
    def vt90_calibrato(self) -> float | None:
        return self.voto_finale


def numero(value: Any, *, massimo: float | None = None) -> float | None:
    """None/NaN/inf, booleani, numeri negativi o fuori intervallo restano ignoti."""
    if value is None or isinstance(value, bool):
        return None
    try:
        parsed = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return parsed if isfinite(parsed) and parsed >= 0 and (massimo is None or parsed <= massimo) else None


def conteggio(value: Any) -> int | None:
    parsed = numero(value)
    return int(parsed) if parsed is not None and parsed.is_integer() else None


def clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def clutch_factor(fatti: int | None, subiti: int | None) -> float:
    """Il contesto assente usa il bonus base, senza inventare un parziale."""
    fatti, subiti = conteggio(fatti), conteggio(subiti)
    if fatti is None or subiti is None:
        return 1.0
    diff = fatti - subiti
    if diff in (-1, 0):
        return 1.0
    if diff == 1:
        return .75
    if diff == 2:
        return .45
    return .20 if diff >= 3 else .30


# Coefficienti per azione; la precisione usa lo scarto in punti percentuali.
# I tiri nello specchio escludono i gol, già valutati nel livello eventi.
PESI_RUOLO = {}
for _ruolo, _tiro, _dribbling, _subito, _duello, _difesa, _target in [
    ('PORTIERE', .15, .15, -.10, .02, .08, 72),
    ('DIFENSORE', .15, .15, -.22, .08, .12, 86),
    ('CENTROCAMPISTA', .18, .15, -.12, .06, .10, 86),
    ('ATTACCANTE', .20, .20, -.04, .04, .05, 78),
]:
    PESI_RUOLO[_ruolo] = {
        'tiri_in_porta_non_gol': _tiro, 'tiri_non_nello_specchio': .02,
        'fuorigioco': -.08, 'passaggi_chiave': .25,
        'scarto_precisione_passaggi': .015, 'dribbling_riusciti': _dribbling,
        'dribbling_subiti': _subito, 'dribbling_falliti': -.04, 'saldo_duelli': _duello,
        'interventi_difensivi': _difesa, 'intercetti': _difesa,
        'tiri_respinti': _difesa, 'respinte_spazzate': _difesa,
        'falli_subiti': .08, 'falli_commessi': -.06,
    }
    if _ruolo == 'PORTIERE':
        PESI_RUOLO[_ruolo].update(parate=.45, impatto_gol_subiti=1., efficacia_parate=1.)
TARGET_PASSAGGI = {'PORTIERE': 72, 'DIFENSORE': 86, 'CENTROCAMPISTA': 86, 'ATTACCANTE': 78}
PESO_GOL = {'PORTIERE': 1.50, 'DIFENSORE': 1.30, 'CENTROCAMPISTA': 1.10, 'ATTACCANTE': 1.00}


def _eventi_rete(lista, totale, peso, rigori=None, riduci_rigore=True):
    declared = conteggio(totale)
    known_list = isinstance(lista, (tuple, list))
    events = list(lista) if known_list else []
    known_count = max(len(events), declared or 0) if known_list or declared is not None else None
    details = []
    remaining_penalties = conteggio(rigori)
    if remaining_penalties is not None:
        remaining_penalties = max(0, remaining_penalties - sum(
            (asdict(e) if isinstance(e, EventoRete) else e or {}).get('su_rigore') is True
            for e in events if isinstance(e, (EventoRete, Mapping))))
    for index in range(known_count or 0):
        source = events[index] if index < len(events) else {}
        source = asdict(source) if isinstance(source, EventoRete) else source if isinstance(source, Mapping) else {}
        fatti, subiti = conteggio(source.get('gol_fatti_prima')), conteggio(source.get('gol_subiti_prima'))
        penalty = source.get('su_rigore') if isinstance(source.get('su_rigore'), bool) else None
        if penalty is None and remaining_penalties is not None:
            penalty = remaining_penalties > 0
            remaining_penalties = max(0, remaining_penalties - int(penalty))
        factor = clutch_factor(fatti, subiti)
        details.append({'gol_fatti_prima': fatti, 'gol_subiti_prima': subiti,
            'contesto_disponibile': fatti is not None and subiti is not None,
            'su_rigore': penalty, 'peso_base': peso, 'clutch': factor,
            'contributo': peso * factor * (.80 if penalty is True and riduci_rigore else 1.0)})
    return known_count, details


def calcola_vt90(dati: DatiPartita | Mapping[str, Any]) -> RisultatoVoto:
    """None non entra come zero; il breakdown conserva disponibilità e pesi.

    Le metriche ignote restano ignote e non amplificano le disponibili.
    La limitazione [-1.50, +2.50] precede K_min; gli eventi non usano K_min.
    I limiti per ruolo e la calibrazione dinamica sono spiegati nel breakdown.
    """
    if isinstance(dati, Mapping):
        allowed = {f.name for f in fields(DatiPartita)}
        dati = DatiPartita(**{k: v for k, v in dati.items() if k in allowed})
    delta_manual,manual_events,manual_labels=manual_breakdown(dati.eventi_manuali)
    confirmed_manual=any(e['gravita']!='AUTO_OPTA' for e in manual_events)
    automatic_event=any(e['gravita']=='AUTO_OPTA' for e in manual_events)
    ruolo = str(dati.ruolo or '').upper()
    minutes = conteggio(dati.minuti_giocati)
    breakdown = {'versione': MODEL_VERSION, 'base': BASE, 'ruolo': ruolo,
                 'minuti': minutes, 'modalita_calcolo':'BASE_FALLBACK', 'eventi': {}, 'statistiche': {}, 'avvisi': [],
                 'delta_manuale':delta_manual,'eventi_manuali':manual_events,'dettaglio_voto':manual_labels}
    def sv(reason):
        breakdown['motivo_sv'] = reason
        return RisultatoVoto(None, None, breakdown)
    if ruolo not in RUOLI:
        return sv('ruolo_non_disponibile')
    if minutes is None or minutes > 120:
        return sv('minutaggio_non_disponibile')
    goals, goal_details = _eventi_rete(dati.lista_gol, dati.gol_totali, PESO_GOL[ruolo], dati.gol_su_rigore)
    assists, assist_details = _eventi_rete(dati.lista_assist, dati.assist_totali, .70, riduci_rigore=False)
    fixed = {'rigori_procurati': .50, 'rigori_parati': 1.50,
             'rigori_sbagliati': -1.20, 'rigori_causati': -.50, 'autogol': -1.00,
             'ammonizioni': -.20, 'espulsioni_dirette': -.75}
    decisive = bool((goals or 0) or (assists or 0)
        or any((conteggio(getattr(dati, key)) or 0) > 0 for key in fixed)
        or (conteggio(dati.espulsioni_totali) or 0) > 0
        or (conteggio(dati.parate) or 0) >= 2 or bool(manual_events))
    if minutes < 15 and not decisive:
        return sv('meno_di_15_minuti_senza_eventi_decisivi')
    event_score = sum(e['contributo'] for e in goal_details + assist_details)
    breakdown['eventi'].update(gol={'conteggio': goals, 'dettagli': goal_details},
        assist={'conteggio': assists, 'dettagli': assist_details})
    event_known = goals is not None or assists is not None
    for key, weight in fixed.items():
        observed = conteggio(getattr(dati, key))
        contribution = observed * weight if observed is not None else None
        breakdown['eventi'][key] = {'conteggio': observed, 'peso': weight, 'contributo': contribution}
        if contribution is not None:
            event_score += contribution
            event_known = True
    if any(e['su_rigore'] is None for e in goal_details):
        breakdown['avvisi'].append('Tipologia di alcuni gol non disponibile: applicato il peso base, senza riduzione da rigore non documentata.')
    if any(not e['contesto_disponibile'] for e in goal_details + assist_details):
        breakdown['avvisi'].append('Parziale di alcuni gol/assist assente: usato clutch 1.0.')
    observed = {f.name: numero(getattr(dati, f.name)) for f in fields(dati)
                if f.name not in {'ruolo', 'ruolo_tattico', 'lista_gol', 'lista_assist','eventi_manuali','statistiche_sofascore','coinvolgimento'}}
    shots, on = observed['tiri_totali'], observed['tiri_in_porta']
    if shots is not None and on is not None and on > shots:
        on = None
        breakdown['avvisi'].append('Tiri in porta superiori ai totali: metrica esclusa.')
    completed, total = observed['passaggi_precisi'], observed['passaggi_totali']
    accuracy = numero(dati.perc_precisione_passaggi, massimo=100)
    if total is not None and completed is not None:
        if completed > total:
            accuracy = None
            breakdown['avvisi'].append('Passaggi precisi superiori ai totali: precisione esclusa.')
        elif total > 0:
            accuracy = 100 * completed / total
    won, lost, duel_total = observed['duelli_vinti'], observed['duelli_persi'], observed['duelli_totali']
    if duel_total is not None and won is not None:
        if won <= duel_total:
            lost = duel_total - won
        else:
            won = lost = None
            breakdown['avvisi'].append('Duelli vinti superiori al totale: saldo escluso.')
    values = {key: observed.get(key) for key in PESI_RUOLO[ruolo]}
    values.update(tiri_in_porta_non_gol=max(0, on - goals) if on is not None and goals is not None else None,
        tiri_non_nello_specchio=shots - on if shots is not None and on is not None else None,
        scarto_precisione_passaggi=accuracy - TARGET_PASSAGGI[ruolo] if accuracy is not None else None,
        saldo_duelli=won - lost if won is not None and lost is not None else None)
    attempted,successful=observed['dribbling_tentati'],observed['dribbling_riusciti']
    values['dribbling_falliti']=attempted-successful if attempted is not None and successful is not None and successful<=attempted else None
    attacking_midfielder=str(dati.ruolo_tattico or '').casefold() in {'attacking_midfield','trequartista'}
    no_attack_bonus=goals==0 and assists==0 and observed['rigori_procurati']==0
    sterile=(ruolo=='ATTACCANTE' or attacking_midfielder) and no_attack_bonus
    weights=dict(PESI_RUOLO[ruolo])
    if sterile:
        weights.update(tiri_in_porta_non_gol=.06,tiri_non_nello_specchio=-.04)
    goalkeeper={}
    if ruolo=='PORTIERE':
        goalkeeper=goalkeeper_terms(observed['parate'],observed['gol_subiti'],minutes)
        values['impatto_gol_subiti']=goalkeeper['conceded_points']
        values['efficacia_parate']=goalkeeper['save_percentage_malus']
    breakdown['portiere']=goalkeeper
    breakdown['ruolo_tattico']=dati.ruolo_tattico
    breakdown['sterilita']={'applicabile':sterile,'rigori_procurati_noti':observed['rigori_procurati'] is not None,
        'riduzione_positivi':.60 if sterile and minutes>=60 and shots is not None and shots>=4 else 1.}
    baseline_stats={key:{'contributo':values.get(key)*weight if values.get(key) is not None else None} for key,weight in weights.items()}
    plans,advanced_info=replacements(dati,baseline_stats,breakdown['sterilita'],preserve_controls=True)
    replaced={}
    for plan in plans:
        for key in plan['sostituisce']:
            weights[key]=0.;replaced[key]=plan['blocco']
        for key,value in plan['termini'].items():weights[key]=1.;values[key]=value
    from app.analysis.vt90_advanced import normalize
    advanced_metrics=normalize(dati.statistiche_sofascore) or {}
    missed=conteggio(dati.grandi_occasioni_mancate)
    manual_miss=any(e['codice_evento']=='GOL_SBAGLIATO_CLAM' for e in manual_events)
    if advanced_metrics.get('xg') is None and missed is not None and not manual_miss and not (observed['rigori_sbagliati'] or 0):
        weights['occasioni_mancate_fallback']=1.
        values['occasioni_mancate_fallback']=-min(.30,.10*missed)
    breakdown['avanzate']=advanced_info
    if plans:breakdown['modalita_calcolo']='ADVANCED'
    from app.analysis.vt90_involvement import involvement
    from app.analysis.vt90_adjustments import selective_malus
    participation_value,participation_info=involvement(dati)
    extra_malus,malus_info=selective_malus(dati,baseline_stats,breakdown['sterilita'],plans,values['dribbling_falliti'])
    breakdown['coinvolgimento']=participation_info
    breakdown['malus_individuali']=malus_info
    if participation_value is not None:
        weights['coinvolgimento_gioco']=1.
        values['coinvolgimento_gioco']=participation_value
    if extra_malus is not None:
        weights['malus_individuali_aggiuntivi']=1.
        values['malus_individuali_aggiuntivi']=extra_malus
    available_weight = sum(abs(weight) for key, weight in weights.items() if values.get(key) is not None)
    full_weight = sum(abs(weight) for weight in weights.values())
    coverage = available_weight / full_weight if full_weight else 0.0
    redistribution = 1.0 if available_weight else None
    if not available_weight and not event_known and not manual_events:
        return sv('statistiche_non_disponibili')
    field_raw = 0.0
    field_positive=field_negative=0.0
    for key, weight in weights.items():
        observed_value = values.get(key)
        contribution = observed_value * weight if observed_value is not None else None
        if ruolo=='PORTIERE' and key=='parate':contribution=goalkeeper['saves_points']
        breakdown['statistiche'][key] = {'valore': observed_value, 'peso': weight,
            'contributo': contribution,
            'contributo_ridistribuito': contribution * redistribution if contribution is not None else None}
        if key in replaced:breakdown['statistiche'][key]['sostituito_da']=replaced[key]
        if contribution is not None:
            field_raw += contribution
            if contribution>0:field_positive+=contribution
            else:field_negative+=contribution
    positive_factor=breakdown['sterilita']['riduzione_positivi']
    breakdown['sterilita'].update(positivi_prima=field_positive,negativi=field_negative,positivi_dopo=field_positive*positive_factor)
    field_redistributed = field_positive*positive_factor+field_negative if redistribution is not None else None
    field_limited = clamp(field_redistributed, -1.50, 2.50) if field_redistributed is not None else None
    k_min = min(1.0, minutes / 70.0)
    statistical_raw=BASE + event_score + (field_limited*k_min if field_limited is not None else 0.)
    pure=statistical_raw if delta_manual!=0 else clamp(statistical_raw,3.,10.)
    conceded=observed['gol_subiti'] if ruolo=='PORTIERE' else observed['gol_subiti_in_campo']
    pure,limits=safeguard(pure,ruolo,goals,assists,observed['rigori_procurati'],conceded,
        observed['rigori_parati'],observed['passaggi_chiave'],attacking_midfielder)
    # Manual observations act after every statistical attenuation/role cap.
    # They are added before the final clamp, never multiplied by minutes.
    pure_before_manual=pure
    pure=clamp(pure+delta_manual,3.,10.)
    breakdown['voto_prima_manuale']=pure_before_manual
    api, diretta = numero(dati.voto_api_football, massimo=10), numero(dati.voto_diretta, massimo=10)
    api = api if api is not None and api >= 1 else None
    diretta = diretta if diretta is not None and diretta >= 1 else None
    benchmark_weights,reference,disagreement=calibration_weights(pure,api,diretta,automatic=automatic_event and not confirmed_manual)
    if confirmed_manual and reference is not None:
        benchmark_weights={'algoritmo':.90,'api_football':(.06 if diretta is not None else .10) if api is not None else 0.,
            'diretta':(.04 if api is not None else .10) if diretta is not None else 0.}
    calibrated = pure * benchmark_weights['algoritmo']
    if api is not None:calibrated += api * benchmark_weights['api_football']
    if diretta is not None:calibrated += diretta * benchmark_weights['diretta']
    calibrated_before_limit=calibrated
    # Manual observations override the old role ceiling. Reapplying it would
    # erase a manually observed save or dilute a negative adjustment.
    if delta_manual==0 and limits['limite_finale'] is not None:calibrated=min(calibrated,limits['limite_finale'])
    breakdown['limiti']=limits
    breakdown['gol_subiti_in_campo']=observed['gol_subiti_in_campo']
    breakdown['politica_dati_mancanti']='solo_metriche_osservate_senza_amplificazione'
    if ruolo=='PORTIERE' and conceded is not None and conceded>=3 and observed['rigori_parati'] is None:
        breakdown['avvisi'].append('Rigori parati non documentati: impossibile verificare la soglia con la relativa eccezione.')
    if conceded is None and ruolo in {'DIFENSORE','PORTIERE'}:
        breakdown['avvisi'].append('Gol subiti durante la presenza non documentati: soglia relativa ai gol non applicata.')
    if sterile is False and (ruolo=='ATTACCANTE' or attacking_midfielder) and observed['rigori_procurati'] is None and goals==0 and assists==0:
        breakdown['avvisi'].append('Rigori procurati non disponibili: sterilita e tetto senza bonus non dedotti da un dato ignoto.')
    breakdown.update(livello_2=event_score, livello_3_grezzo=field_raw if available_weight else None,
        copertura_metriche=coverage, fattore_ridistribuzione=redistribution,
        livello_3_ridistribuito=field_redistributed, livello_3_limitato=field_limited,
        k_min=k_min, livello_3_applicato=field_limited * k_min if field_limited is not None else None,
        voto_algoritmo=pure, calibrazione={'pesi': benchmark_weights,
            'voto_api_football': api, 'voto_diretta': diretta, 'riferimento':reference, 'scarto':disagreement,
            'dinamica':not confirmed_manual and benchmark_weights['algoritmo']<(.85 if automatic_event else .80), 'peso_massimo_esterno':.10 if confirmed_manual else .45,
            'regola':'manuale_10' if confirmed_manual else 'auto_opta_15_45' if automatic_event else 'standard_20_45',
            'prima_del_limite':calibrated_before_limit, 'voto_non_arrotondato': calibrated})
    return RisultatoVoto(round(clamp(calibrated, 1.0, 10.0), 1), pure, breakdown)


def esempi():
    return {
        'Attaccante, dati forniti': DatiPartita('ATTACCANTE', 90, gol_totali=0,
            tiri_in_porta=3, dribbling_tentati=3, dribbling_riusciti=3,
            duelli_totali=9, duelli_vinti=6, passaggi_chiave=1, intercetti=1,
            voto_api_football=8.45),
        'Doppietta: 1-1 e 5-1 prima del gol': DatiPartita('ATTACCANTE', 90,
            lista_gol=[EventoRete(1, 1, False), EventoRete(5, 1, False)],
            gol_totali=2, tiri_totali=4, tiri_in_porta=3, passaggi_chiave=1,
            voto_api_football=8.6, voto_diretta=8.0),
        'Difensore, sconfitta 0-1': DatiPartita('DIFENSORE', 90, gol_totali=0,
            interventi_difensivi=10, perc_precisione_passaggi=92),
    }


if __name__ == '__main__':
    import json
    from dataclasses import replace
    examples=esempi()
    synthetic=DatiPartita('ATTACCANTE',90,gol_totali=0,assist_totali=0,rigori_procurati=0,
        tiri_totali=3,tiri_in_porta=3,passaggi_chiave=1,duelli_vinti=6,duelli_persi=3,
        dribbling_tentati=3,dribbling_riusciti=3,intercetti=1,voto_api_football=8.45)
    examples['Profilo sintetico CDK senza gol · BASE_FALLBACK']=synthetic
    examples['Profilo sintetico CDK senza gol · ADVANCED']=replace(synthetic,
        statistiche_sofascore=StatisticheSofaScore(xg=1.145,xgot=1.799,xa=.19,
            conduzioni_progressive=6,possessi_persi=13))
    for nome, dati in examples.items():
        result = calcola_vt90(dati)
        print(json.dumps({'profilo': nome, 'VT90': result.vt90,
            'breakdown': {k:v for k,v in result.breakdown.items() if k!='calibrazione'}}, ensure_ascii=False, indent=2))
