"""Emit kind and SKU for each difference, preserving text including leading zeroes."""
import csv
import sys


def rows(path):
    with open(path, newline="", encoding="utf-8") as stream:
        reader = csv.reader(stream)
        next(reader)
        yield from reader


def dictionary():
    left = {row[0]: row for row in rows("left.csv")}
    for row in rows("right.csv"):
        previous = left.pop(row[0], None)
        if previous is None:
            print("added", row[0])
        elif previous != row:
            print("changed", row[0])
    for key in left:
        print("removed", key)


def pandas_merge():
    import pandas as pd

    def read(path):
        return pd.read_csv(path, dtype=str, na_filter=False)

    left, right = read("left.csv"), read("right.csv")
    data = left.merge(right, on="sku", how="outer", indicator=True)
    for origin, kind in [("left_only", "removed"), ("right_only", "added")]:
        for key in data.loc[data["_merge"] == origin, "sku"]:
            print(kind, key)
    different = data["_merge"] != "both"
    for column in left.columns[1:]:
        different |= data[column + "_x"] != data[column + "_y"]
    for key in data.loc[different & (data["_merge"] == "both"), "sku"]:
        print("changed", key)


if __name__ == "__main__":
    {"python": dictionary, "pandas": pandas_merge}[sys.argv[1]]()
