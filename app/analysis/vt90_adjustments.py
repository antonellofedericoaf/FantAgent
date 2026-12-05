"""Bounded differential maluses; preserve existing positive contributions and exclusions."""
from app.analysis.vt90_advanced import replacements


def selective_malus(data,base_stats,sterility,plans,failed_dribbles):
    info={'components':{},'total_before_cap':0.,'total':0.,'cap':.60}
    if data.ruolo=='PORTIERE':
        return None,info
    stronger,_=replacements(data,base_stats,sterility,strengthened=True,preserve_controls=True)
    old={key:value for plan in plans for key,value in plan['termini'].items()}
    new={key:value for plan in stronger for key,value in plan['termini'].items()}
    for label,key in [('duelli','av_duelli'),('precisione','av_precisione_meta'),
                      ('controlli','av_controlli'),('spreco_xg','av_spreco_xg')]:
        if key in old and key in new:
            info['components'][label]=min(0.,new[key]-old[key])
    if failed_dribbles is not None:
        info['components']['dribbling']=-min(.30,.04*failed_dribbles)
    total=sum(info['components'].values())
    info.update(total_before_cap=total,total=max(-.60,total))
    # A zero optional adjustment must not create spurious metric coverage.
    return (info['total'] if info['total']<0 else None),info
