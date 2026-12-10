import pandas as pd
from .feature_engineering import CATEGORICAL, FEATURES, prepare_forecast_features
class ForecastPreprocessor:
    def fit(self, df):
        x = prepare_forecast_features(df)
        self.categories = {c: sorted(x[c].astype(str).unique().tolist()) for c in CATEGORICAL}
        return self
    def transform(self, df):
        x = prepare_forecast_features(df)
        for c in CATEGORICAL:
            values = x[c].astype(str)
            x[c] = pd.Categorical(values.where(values.isin(self.categories[c])), categories=self.categories[c])
        return x[FEATURES]

