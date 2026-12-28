"""第八课：商品 CSV 一键入库、清洗核验与日志记录。"""
import argparse
import logging
from pathlib import Path
import tomllib

from import_ods import BASE, connect_local, load_batch, read_batch

log = logging.getLogger("etl")


def check_views(db, batch, expected):
    # 视图随查询读取当前事务中的新数据，无须每批重建。
    with db.cursor() as cur:
        def one(sql):
            cur.execute(sql, (batch,))
            return cur.fetchone()

        total, unique, bad, known, missing, unknown, unlocated = one("""
            select count(*), count(distinct product_id),
                   count(case when name is null or display_price is null or display_price <= 0
                              or (payment_text is not null and payment_min is null) then 1 end),
                   count(payment_min), count(*) - count(payment_text),
                   count(case when brand is null or brand = '待核查' then 1 end),
                   count(*) - count(province)
            from dwd_product_detail where batch_id = %s
        """)
        if total != expected or unique != expected or bad:
            raise ValueError(f"DWD 核验失败，明细 {total}，不同商品 {unique}，异常行 {bad}")
        log.info("DWD 明细 %d，付款人数可解析 %d", total, known)
        if missing or unknown or unlocated:
            log.warning("待核查：付款信息缺失 %d，品牌待核查 %d，省份未知 %d", missing, unknown, unlocated)

        # 四个维度各自覆盖整批商品，不将四份汇总相加。
        for dim in ("brand", "shop", "region", "price"):
            counts = one(f"""select sum(product_count), sum(payment_known_count)
                             from dws_{dim}_stats where batch_id = %s""")
            if counts != (total, known):
                raise ValueError(f"DWS {dim} 汇总不一致")
        log.info("DWS 品牌、店铺、地区、价格区间均通过")

        overview = one("""select product_count, missing_payment_count, unknown_region_count,
                                 avg_price, median_price
                          from ads_dashboard_overview where batch_id = %s""")
        prices = one("""select sum(product_count), sum(missing_count)
                        from ads_price_distribution where batch_id = %s""")
        if not overview or overview[:3] != (total, missing, unlocated) or prices != (total, missing):
            raise ValueError("ADS 概览或价格分布与明细不一致")
        for dim, col, excluded in (("brand","brand","待核查"), ("shop","shop_name","未标注"),
                                   ("region","province","未标注")):
            cur.execute(f"""select coalesce(sum(product_count), 0) from dws_{dim}_stats
                            where batch_id = %s and {col} <> %s""", (batch, excluded))
            target = cur.fetchone()
            if one(f"select coalesce(sum(product_count), 0) from ads_{dim}_ranking where batch_id = %s") != target:
                raise ValueError(f"ADS {dim} 排名覆盖数量不一致")
        log.info("ADS 概览、价格分布和三份排名核验通过，均价 %s，中位数 %s", *overview[3:])


def run(db, batch, rows, dry_run=False):
    # 通过全部检查再一次提交。失败时撤销本次新增记录。
    try:
        added = load_batch(db, batch, rows, commit=False)
        log.info("ODS 本次待提交 %d，已存在 %d", added, len(rows) - added)
        check_views(db, batch, len(rows))
        if dry_run:
            db.rollback()
        else:
            db.commit()
    except Exception:
        db.rollback()
        raise
    return added


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", nargs="?", type=Path, help="默认取文件名时间最新的 Chrome 批次")
    parser.add_argument("--dry-run", action="store_true", help="完成核验后回滚，不保留新增记录")
    args = parser.parse_args()
    folder = BASE / "outputs/taobao"
    logs = BASE / "logs"
    logs.mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(), logging.FileHandler(logs / "etl.log", encoding="utf8")])
    try:
        path = args.csv or max(folder.glob("chrome_????????_??????.csv"), default=None)
        if path is None:
            raise ValueError("未找到 Chrome 批次文件，请指定 CSV 路径")
        log.info("开始处理 %s", path.name)
        rows = read_batch(path)
        with connect_local() as db:
            added = run(db, path.stem, rows, args.dry_run)
        log.info("%s，核验 %d 条，实际新增 %d 条", "试运行已回滚" if args.dry_run else "已提交",
                 len(rows), 0 if args.dry_run else added)
    except (tomllib.TOMLDecodeError, KeyError):
        log.error("请检查本机 secrets.toml 的 mysql 配置")
        return 1
    except ValueError as exc:
        log.error("处理失败：%s", exc)
        return 1
    except Exception as exc:
        log.error("处理失败，检查文件、数据库连接及视图。错误类型 %s，编号 %s",
                  type(exc).__name__, getattr(exc, "errno", None))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
