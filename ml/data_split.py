from .config import REPORT_DIR, save_json
def chronological_split(df, report=False):
    times = df.timestamp.drop_duplicates().sort_values()
    a,b = int(len(times)*.7),int(len(times)*.85)
    if a<1 or b<=a or b>=len(times): raise ValueError("Insufficient timestamps")
    parts = (df[df.timestamp<times.iloc[a]],df[(df.timestamp>=times.iloc[a]) & (df.timestamp<times.iloc[b])],df[df.timestamp>=times.iloc[b]])
    if report: save_json(REPORT_DIR/"data_split.json", {k:{"rows":len(p),"start":str(p.timestamp.min()),"end":str(p.timestamp.max())} for k,p in zip(["train","validation","test"],parts)})
    return parts

