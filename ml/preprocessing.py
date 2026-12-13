import pandas as pd
from .feature_engineering import CATEGORICAL, FEATURES, prepare_forecast_features
class ForecastPreprocessor:
    def __init__(self, drop_features=()):
        self.drop_features = tuple(drop_features)

    def fit(self, df):
        x = prepare_forecast_features(df)
        self.categories = {c: sorted(x[c].astype(str).unique().tolist()) for c in CATEGORICAL}
        unknown = set(self.drop_features) - set(FEATURES)
        if unknown:
            raise ValueError(f"Unknown forecast features to drop: {sorted(unknown)}")
        return self
    def transform(self, df):
        x = prepare_forecast_features(df)
        for c in CATEGORICAL:
            values = x[c].astype(str)
            x[c] = pd.Categorical(values.where(values.isin(self.categories[c])), categories=self.categories[c])
        dropped = getattr(self, "drop_features", ())
        return x[[feature for feature in FEATURES if feature not in dropped]]

