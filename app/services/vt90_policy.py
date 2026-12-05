"""One public statistical vote; historical calibrated columns remain compatibility aliases."""


def single_rating(row):
    result = dict(row)
    for old,current in (("vt90_calibrated","vt90"),("fvt90_calibrated","fvt90")):
        if old in result:
            result[old] = result.get(current)
        if old+"_sample_size" in result:
            result[old+"_sample_size"] = result.get(current+"_sample_size",0)
    return result
