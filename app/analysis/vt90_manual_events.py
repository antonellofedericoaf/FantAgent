"""Manual match observations: fixed, versioned weights chosen by an admin."""
from dataclasses import dataclass, asdict
from decimal import Decimal
from typing import Literal, Mapping, Any

GRAVITA=Literal['AUTO_OPTA','GRAVE','GRAVISSIMO']
EVENTI_MANUALI={
    'ERR_PORTIERE_GOL':{'label':'Errore portiere che causa gol','AUTO_OPTA':-.75,'GRAVE':-1.20,'GRAVISSIMO':-1.95},
    'ERR_MOVIMENTO_GOL':{'label':'Errore giocatore che causa gol, es. retropassaggio','AUTO_OPTA':-.70,'GRAVE':-1.10,'GRAVISSIMO':-1.80},
    'ERR_NON_GOL':{'label':'Errore grave / palla persa da ultimo uomo senza gol subito','GRAVE':-.50,'GRAVISSIMO':-.85},
    'GOL_SBAGLIATO_CLAM':{'label':'Gol clamoroso divorato sotto porta','GRAVE':-.70,'GRAVISSIMO':-1.15},
    'RIGORE_CAUSATO_GOL':{'label':'Fallo / mani che causa rigore poi segnato','AUTO_OPTA':-.60,'GRAVE':-.60,'GRAVISSIMO':-1.00},
    'RIGORE_CAUSATO_NO_GOL':{'label':'Fallo / mani che causa rigore poi sbagliato o parato','AUTO_OPTA':-.30,'GRAVE':-.30,'GRAVISSIMO':-.55},
    'ESPULSIONE_CLAMOROSA':{'label':'Espulsione per follia / reazione, extra oltre al rosso base','GRAVE':-.70,'GRAVISSIMO':-1.20},
    'SALVATAGGIO_MIRACOLO':{'label':'Salvataggio sulla linea / intervento prodigioso equivalente a un gol','GRAVE':.70,'GRAVISSIMO':1.15},
}


@dataclass(frozen=True)
class EventoManualeGiocatore:
    id_partita:int
    id_giocatore:int
    codice_evento:str
    gravita:GRAVITA='GRAVE'
    note_opzionali:str|None=None

    def __post_init__(self):
        for value in [self.id_partita,self.id_giocatore]:
            if isinstance(value,bool) or not isinstance(value,int) or value<1:raise ValueError('Partita e giocatore devono avere identificativi validi.')
        if self.codice_evento not in EVENTI_MANUALI:raise ValueError('Codice evento manuale non valido.')
        if self.gravita not in {'AUTO_OPTA','GRAVE','GRAVISSIMO'}:raise ValueError('Gravita non valida.')
        if self.gravita=='AUTO_OPTA' and 'AUTO_OPTA' not in EVENTI_MANUALI[self.codice_evento]:raise ValueError('Evento non consentito per AUTO_OPTA.')
        if self.note_opzionali is not None and (not isinstance(self.note_opzionali,str) or len(self.note_opzionali)>2000):raise ValueError('Note: massimo 2000 caratteri.')


def manual_breakdown(events):
    if events is None:events=[]
    if not isinstance(events,(list,tuple)):raise ValueError('Gli eventi manuali devono essere una lista.')
    applied=[];total=Decimal('0');automatic_seen=set()
    for item in events:
        event=item if isinstance(item,EventoManualeGiocatore) else EventoManualeGiocatore(**dict(item)) if isinstance(item,Mapping) else None
        if event is None:raise ValueError('Evento manuale non valido.')
        if event.gravita=='AUTO_OPTA':
            identity=(event.id_partita,event.id_giocatore,event.codice_evento)
            if identity in automatic_seen:continue
            automatic_seen.add(identity)
        impact=EVENTI_MANUALI[event.codice_evento][event.gravita]
        applied.append({**asdict(event),'impatto':impact});total+=Decimal(str(impact))
    identities={(e['id_partita'],e['id_giocatore']) for e in applied}
    if len(identities)>1:raise ValueError('Gli episodi devono riguardare lo stesso giocatore nella stessa partita.')
    return float(total),applied,[f"{e['codice_evento']} [{e['gravita']}] ({e['impatto']:+.2f})" for e in applied]
