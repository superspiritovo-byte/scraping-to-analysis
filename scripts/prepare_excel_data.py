"""导出 Excel 制作所需的原始样本及独立 pandas 核对值。"""
import json
import sys
from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from dashboard_data import PRICE, load_data


def main():
    source = BASE / "taobao_laptops_50.csv"
    try:
        raw = pd.read_csv(source, encoding="utf-8-sig")
    except UnicodeDecodeError:
        raw = pd.read_csv(source, encoding="gb18030")
    df = load_data(source)
    rows = [[i + 1, r["名称"], float(r[PRICE]),
             None if pd.isna(r["价格说明"]) else r["价格说明"], r["商品链接"]]
            for i, r in raw.iterrows()]
    summary = dict(count=len(df), mean=df[PRICE].mean(), median=df[PRICE].median(),
                   min=df[PRICE].min(), max=df[PRICE].max(),
                   bands=df["价格区间"].value_counts(sort=False).tolist(),
                   missing=int(raw["价格说明"].isna().sum()), duplicates=int(df["同名待核查"].sum()))
    output = BASE / "outputs/resume-evidence"
    output.mkdir(parents=True, exist_ok=True)
    (output / "data.json").write_text(json.dumps(dict(rows=rows, summary=summary), ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
