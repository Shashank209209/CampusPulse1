import numpy as np
def calibrate(y,p):
    return float(np.quantile(np.abs(np.asarray(y)-p),.9,method="higher"))
def bounds(p,q):
    return np.maximum(0,p-q),p+q
def evaluate(y,p,q):
    lo,hi=bounds(p,q)
    return {"nominal_coverage":.9,"empirical_coverage":float(((y>=lo)&(y<=hi)).mean()),"mean_width_kwh":float((hi-lo).mean())}

