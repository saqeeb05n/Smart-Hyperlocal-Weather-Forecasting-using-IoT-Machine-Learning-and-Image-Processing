import pandas as pd
df = pd.read_csv("bengaluru.csv")
print("Raw shape:", df.shape)
print("Columns:", df.columns.tolist())
print(df.head())
