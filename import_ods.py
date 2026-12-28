"""导入一份 Chrome 商品 CSV，使用文件名作为批次编号。"""
import argparse
import csv
from datetime import datetime
from pathlib import Path
import tomllib

import mysql.connector

BASE = Path(__file__).resolve().parent
HEADER = "名称,页面展示价格（元）,价格说明,商品链接,商品ID,页码,关键词,采集时间,店铺名称,付款人数展示值,发货地区,品牌".split(",")
COLUMNS = """name, display_price_raw, price_note, detail_url, product_id, page_no,
             keyword, collected_at, shop_name, payment_text, ship_region, brand"""


def read_batch(path):
    # 仅转换表中要求的页码与时间，价格和付款人数保留展示原文。
    rows = {}
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file)
        if next(reader, None) != HEADER:
            raise ValueError("请使用新版 12 列商品 CSV，检查表头和顺序")
        for line, row in enumerate(reader, 2):
            if len(row) != len(HEADER) or not row[4].isdecimal() or row[4] in rows:
                raise ValueError(f"第 {line} 行字段数异常、商品 ID 无效或重复")
            row[5] = int(row[5])
            row[7] = datetime.strptime(row[7], "%Y-%m-%dT%H:%M:%S")
            rows[row[4]] = tuple(row)
    if not rows:
        raise ValueError("文件没有商品记录")
    return rows


def load_batch(db, batch, rows, *, commit=True):
    # 同批次已存在的记录须完全一致，防止用改过的文件覆盖历史。
    with db.cursor() as cursor:
        def fetch_batch():
            cursor.execute(f"select {COLUMNS} from ods_product_snapshots where batch_id = %s", (batch,))
            return {row[4]: row for row in cursor.fetchall()}

        existing = fetch_batch()
        if any(rows.get(key) != value for key, value in existing.items()):
            raise ValueError("同名批次与文件内容冲突，已停止导入")
        new = [(batch, *row) for key, row in rows.items() if key not in existing]
        if new:
            cursor.executemany(
                f"insert into ods_product_snapshots (batch_id, {COLUMNS}) values ({', '.join(['%s'] * 13)})",
                new,
            )
        # 提交前逐行核验全部来源字段。
        if fetch_batch() != rows:
            raise ValueError("入库数据与原文件不一致")
    if commit:
        db.commit()
    return len(new)


def connect_local():
    config = tomllib.loads((BASE / ".streamlit/secrets.toml").read_text(encoding="utf-8-sig"))["mysql"]
    if config.get("host", "localhost") not in ("localhost", "127.0.0.1"):
        raise ValueError("本练习只连接本机 MySQL")
    config.update(database="scraping_to_analysis", autocommit=False, charset="utf8mb4")
    return mysql.connector.connect(**config)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    path = parser.parse_args().csv
    rows = read_batch(path)
    with connect_local() as db:
        try:
            added = load_batch(db, path.stem, rows)
        except Exception:
            db.rollback()
            raise
    print(f"{path.stem} 新增 {added} 条，已存在 {len(rows)-added} 条，核对通过 {len(rows)} 条")
