"""Traditional 13 vote columns and team blocks, with separate Tattica90 audits."""
from collections import defaultdict
import csv
from io import BytesIO,StringIO
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font,PatternFill
from app.services.vt90_service import Vt90Service

STANDARD_HEADERS=['Cod.','Ruolo','Nome','Voto','Gf','Gs','Rp','Rs','Rf','Au','Amm','Esp','Ass']
SCHEMA_REFERENCE='https://github.com/sasadangelo/fantacalcio/blob/main/fantacalcio_scores_processor.py'


def safe_text(value):
    return ILLEGAL_CHARACTERS_RE.sub('',str(value))[:32767] if value is not None else None


def safe_csv(value):
    if isinstance(value,str) and value[:1] in {'=','+','-','@','\t','\r'}:return "'"+value
    return value


def standard_row(row,mode):
    values=row['inputs'];goals=values.get('gol_totali');penalties=values.get('gol_su_rigore')
    if goals==0:penalties=0
    open_play=goals-penalties if goals is not None and penalties is not None and penalties<=goals else None
    vote=row.get('vt90')
    return [row.get('listone_id'),str(row.get('classic_role') or '').upper(),row.get('listone_name') or row['player'],
        vote if vote is not None else 'S.V.',open_play,values.get('gol_subiti') if row['role']=='PORTIERE' else 0,
        values.get('rigori_parati'),values.get('rigori_sbagliati'),penalties,values.get('autogol'),
        values.get('ammonizioni'),values.get('espulsioni_totali'),values.get('assist_totali')]


class Vt90ExportService:
    @staticmethod
    def excel(rows,season,round_number,mode='pure'):
        if mode not in {'pure','calibrated'}:raise ValueError('Versione VT90 non valida.')
        mode='pure'  # Older version=calibrated requests use the same single vote.
        wb=Workbook();sheet=wb.active;sheet.title='Fantacalcio'
        sheet.append([f'Voti Tattica90 {round_number}ª giornata di campionato'])
        sheet.append([f'Stagione {season} · fonte Tattica90 · '+'VT90'])
        sheet.append(['Valutazioni Tattica90 indipendenti; schema file voti con 13 colonne.'])
        sheet.append([''])
        groups=defaultdict(list);unlinked=[]
        for row in rows:
            if row.get('listone_id') is None:unlinked.append(row)
            else:groups[row.get('team') or 'Squadra non disponibile'].append(row)
        for team,players in sorted(groups.items()):
            sheet.append([team.upper()]);sheet.append(STANDARD_HEADERS)
            for cell in sheet[sheet.max_row]:
                cell.font=Font(bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='123252')
            for row in sorted(players,key=lambda r:(str(r.get('classic_role')),r['player'])):
                sheet.append(standard_row(row,mode));sheet.cell(sheet.max_row,4).number_format='0.0'
        sheet.column_dimensions['C'].width=30
        for letter in ['A','B','D','E','F','G','H','I','J','K','L','M']:sheet.column_dimensions[letter].width=12
        audit=wb.create_sheet('Tattica90')
        audit.append(['Cod.','ID locale','Calciatore','Squadra','VT90','FVT90','Copertura statistiche','Bonus mancanti','Aggiornamento VT90','Ultimo calcolo'])
        for r in rows:audit.append([r.get('listone_id'),r['player_id'],r['player'],r.get('team'),r['vt90'],r['fvt90'],r['coverage'],', '.join(r.get('fantasy_missing') or []),'Da aggiornare' if r.get('is_stale') else 'Aggiornato',r.get('calculated_at')])
        audit.freeze_panes='A2';audit.auto_filter.ref=audit.dimensions
        if unlinked:
            missing=wb.create_sheet('Non associati');missing.append(['ID locale','Calciatore','Squadra','Motivo'])
            for r in unlinked:missing.append([r['player_id'],r['player'],r.get('team'),'Codice listone non associato: nessun codice esterno inventato.'])
        notes=wb.create_sheet('Regolamento')
        records=[('Fonte','Tattica90'),('Modello',Vt90Service.MODEL_VERSION),('Base voto',Vt90Service.metadata()['base']),('VT90','Voto statistico indipendente dai voti editoriali API-Football e Diretta.'),('Dati mancanti VT90','Nessuna amplificazione delle metriche osservate.'),('Soglie','Tetti per portieri/attacco, attenuazione oltre soglia per difensori/centrocampisti; dettaglio nell’app.'),('Statistiche avanzate','Sostituzione per blocchi con limiti; BASE per dati mancanti. Portieri invariati.'),('Giornata',round_number),('Voto pubblicato','VT90'),
            ('Schema',', '.join(STANDARD_HEADERS)),('Gol su azione',3),('Gol su rigore',2.5),('Assist',1),('Rigore parato',3),('Rigore sbagliato',-3),('Autogol',-2),('Ammonizione',-.5),('Espulsione',-1),('Gol subito portiere',-1),
            ('Gf','Gol su azione; i rigori sono solo nella colonna Rf.'),('Dati mancanti','Cella vuota: dato ignoto. Zero: conteggio disponibile uguale a zero.'),
            ('Giocatori senza codice listone',len(unlinked)),('Riferimento struttura',SCHEMA_REFERENCE),('Import automatico Leghe','Non verificato. Fonte voti Tattica90 indipendente.')]
        if any(r.get('is_stale') for r in rows):
            records.append(('Aggiornamento','Voti già salvati; aggiornamento dei dati in corso o in preparazione.'))
        for record in records:notes.append(record)
        for ws in wb:
            for row in ws:
                for cell in row:
                    if isinstance(cell.value,str):cell.value=safe_text(cell.value);cell.data_type='s'
        stream=BytesIO();wb.save(stream);return stream.getvalue()

    @staticmethod
    def csv(rows):
        target=StringIO(newline='');writer=csv.writer(target,delimiter=';')
        writer.writerow(['Cod.','ID locale','ID API-Football','Calciatore','Squadra','Ruolo','Data','VT90','FVT90','Presenze VT90','Presenze FVT90','Copertura statistiche','Aggiornamento VT90','Ultimo calcolo'])
        for row in rows:
            values=[row.get('listone_id'),row['player_id'],row.get('api_player_id'),row['player'],row.get('team'),row.get('classic_role'),row.get('date'),
                row.get('vt90'),row.get('fvt90'),
                row.get('vt90_sample_size'),row.get('fvt90_sample_size'),row.get('coverage'),'Da aggiornare' if row.get('is_stale') else 'Aggiornato',row.get('calculated_at')]
            writer.writerow([safe_csv(safe_text(v)) if isinstance(v,str) else v for v in values])
        return ('\ufeff'+target.getvalue()).encode('utf-8')
