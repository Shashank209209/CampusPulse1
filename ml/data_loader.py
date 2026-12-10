import pandas as pd
from .config import DATASET_PATH
from .feature_engineering import timestamps
def load_dataset(path=DATASET_PATH):
    df = pd.read_csv(path)
    df["timestamp"] = timestamps(df.timestamp)
    return df.sort_values(["timestamp","room_id"]).reset_index(drop=True)

