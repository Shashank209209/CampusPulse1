import pandas as pd
def mean_baseline(train, test):
    means=train.groupby("room_id").observed_energy_kwh.mean()
    return test.room_id.map(means).fillna(train.observed_energy_kwh.mean()).to_numpy()
def lag_baseline(history, test, days):
    lookup=history.set_index(["room_id","timestamp"]).observed_energy_kwh
    keys=pd.MultiIndex.from_arrays([test.room_id,test.timestamp-pd.Timedelta(days=days)])
    return lookup.reindex(keys).to_numpy()

