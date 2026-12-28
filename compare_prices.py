"""第十课：用旧版三页 CSV 和已入库批次做只读价格对比。"""
from collections import Counter
import csv
from datetime import datetime
import json
import re
from import_ods import BASE, connect_local


def compare(old_path, batch):
    with old_path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    keywords = {r["关键词"] for r in rows}
    pages = {int(r["页码"]) for r in rows}
    if len(keywords) != 1 or pages != set(range(1, max(pages) + 1)):
        raise ValueError("旧批次需要单一关键词和连续页码")
    keyword = keywords.pop()
    data = [{"id": r["商品ID"], "price": r["页面展示价格（元）"],
             "time": r["采集时间"], "name": r["名称"]} for r in rows]
    if len({r["id"] for r in data}) != len(data) or any(
        not r["id"].isdecimal() or not re.fullmatch(r"\d{1,10}(?:\.\d{1,2})?", r["price"]) for r in data
    ):
        raise ValueError("旧批次商品编号重复或价格格式异常")
    params = (batch, keyword, max(pages))
    with connect_local() as db, db.cursor(dictionary=True) as cur:
        db.start_transaction(readonly=True, consistent_snapshot=True)
        cur.execute("""select min(collected_at) as start_time, count(distinct page_no) as pages,
                       count(*) as total from dwd_product_detail
                       where batch_id = %s and keyword = %s and page_no <= %s""", params)
        info = cur.fetchone()
        if info["pages"] != len(pages) or info["start_time"] <= max(datetime.fromisoformat(r["time"]) for r in data):
            raise ValueError("新批次页数不足或采集时间顺序不符")
        sql = (BASE / "sql/07_price_history.sql").read_text(encoding="utf8")
        cur.execute(sql, (json.dumps(data, ensure_ascii=False), *params))
        result = cur.fetchall()
    counts = Counter(r["对比结果"] for r in result)
    if len(result) - counts["仅本次出现"] != len(rows) or len(result) - counts["仅上次出现"] != info["total"]:
        raise ValueError("两批商品数核验失败")
    out = old_path.parent / f"compare_{old_path.stem}_{batch}.csv"
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=result[0].keys())
        writer.writeheader()
        writer.writerows(result)
    print(keyword, len(pages), "页", len(rows), info["total"], counts, out)


if __name__ == "__main__":
    compare(BASE / "outputs/taobao/chrome_20261219_170155.csv", "chrome_20261219_171204")
