"""Administrator-controlled public prices, duration discounts and Basic thresholds."""
from sqlalchemy import text
from app.database.connection import engine


class PlanSettingsService:
    DEFAULT_LIMITS = dict(analysis=3,player_form=7,deals=7,probable_lineups=1,
                          league_simulation=3,managed_leagues=1,squad_create=1,squad_save=1,squad_evaluate=1,squad_advice=1)

    @staticmethod
    def offers(config):
        definitions=[('monthly','Mensile',1,0,'month',1),
                     ('semiannual','Semestrale',6,config.get('semiannual_discount_percent',30),'month',6),
                     ('annual','Annuale',12,config.get('annual_discount_percent',60),'year',1)]
        result=[]
        for code,label,months,discount,interval,count in definitions:
            amount=(config['price_cents']*months*(100-discount)+50)//100
            if amount<1:raise ValueError('Lo sconto produce un importo inferiore a un centesimo. Aumenta il prezzo o riduci lo sconto.')
            result.append({'code':code,'label':label,'months':months,'discount_percent':discount,
                           'price_cents':amount,'currency':'EUR','interval':interval,'interval_count':count})
        return result

    @classmethod
    def get(cls):
        with engine.connect() as c:
            row=c.execute(text('SELECT price_cents,limits,revision,semiannual_discount_percent,annual_discount_percent FROM plan_settings WHERE id=1')).mappings().one()
        result={**dict(row),'limits':{**cls.DEFAULT_LIMITS,**row['limits']},'currency':'EUR','interval':'month'}
        return {**result,'offers':cls.offers(result)}

    @classmethod
    def update(cls,price_cents,limits,user_id,revision,*,semiannual_discount_percent=None,annual_discount_percent=None):
        import json
        if type(price_cents) is not int or not 1<=price_cents<=100000:
            raise ValueError('Prezzo non valido.')
        if set(limits)!=set(cls.DEFAULT_LIMITS) or any(type(v) is not int or not 0<=v<=10000 for v in limits.values()):
            raise ValueError('Indica tutte le soglie con valori interi fra 0 e 10000.')
        if any(value is not None and (type(value) is not int or not 0<=value<=99) for value in (semiannual_discount_percent,annual_discount_percent)):
            raise ValueError('Gli sconti devono essere percentuali intere fra 0 e 99.')
        with engine.begin() as c:
            changed=c.execute(text('''UPDATE plan_settings SET price_cents=:price,limits=CAST(:limits AS JSONB),
                semiannual_discount_percent=COALESCE(:semi,semiannual_discount_percent),
                annual_discount_percent=COALESCE(:annual,annual_discount_percent),
                revision=revision+1,updated_at=NOW(),updated_by=:user WHERE id=1 AND revision=:revision
                RETURNING price_cents,semiannual_discount_percent,annual_discount_percent'''),
                {'price':price_cents,'limits':json.dumps(limits),'user':user_id,'revision':revision,
                 'semi':semiannual_discount_percent,'annual':annual_discount_percent}).mappings().first()
            if changed is None:
                from fastapi import HTTPException
                raise HTTPException(409,'Le impostazioni sono cambiate. Ricarica prima di salvare.')
            cls.offers(changed)  # Invalid totals roll back the settings change.
        return cls.get()
