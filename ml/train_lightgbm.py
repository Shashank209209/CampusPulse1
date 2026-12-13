from .config import SEED
from .preprocessing import ForecastPreprocessor
from .evaluate_forecast import metrics
def train_forecast(train,valid,*,drop_features=()):
    import lightgbm as lgb
    prep=ForecastPreprocessor(drop_features=drop_features).fit(train)
    x,v=prep.transform(train),prep.transform(valid)
    best=None
    for leaves,rate in [(31,.08),(63,.05)]:
        model=lgb.LGBMRegressor(n_estimators=350,learning_rate=rate,num_leaves=leaves,max_depth=9,min_child_samples=40,subsample=.85,subsample_freq=1,colsample_bytree=.85,reg_alpha=.1,reg_lambda=.1,random_state=SEED,n_jobs=4,verbosity=-1)
        model.fit(x,train.normal_energy_kwh,eval_set=[(v,valid.normal_energy_kwh)],eval_metric="l1",callbacks=[lgb.early_stopping(25,verbose=False)])
        score=metrics(valid.normal_energy_kwh,model.predict(v).clip(min=0))["mae"]
        if best is None or score<best[0]: best=(score,model)
    return best[1],prep
if __name__=="__main__":
    from .train_pipeline import main
    main()

