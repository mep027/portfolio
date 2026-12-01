import pandas as pd

from pathlib import Path

HERE = Path(__file__).parent
reviews = pd.read_json(HERE / "Handmade_Products.jsonl.gz", lines=True)
meta = pd.read_json(HERE / "meta_Handmade_Products.jsonl.gz", lines=True)

print(reviews.head(3).T)
print(meta.head(3).T)

# How often is store missing?
print("Missing store:", meta["store"].isna().mean())

# Join reviews to stores, then count repeat customers per store
df = reviews.merge(meta[["parent_asin", "store"]], on="parent_asin")
counts = df.groupby(["user_id", "store"]).size()
print("User-store pairs:", len(counts))
print("Pairs with 2+ reviews:", (counts >= 2).sum())
print("Repeat rate:", (counts >= 2).mean())