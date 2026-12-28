"""看板的数据读取和筛选，不依赖页面组件，便于测试与学习。"""

from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
import pandas as pd

PRICE = "页面展示价格（元）"
LABELS = ["低于3000", "3000至不足5000", "5000至不足8000", "8000及以上"]


def load_data(path: Path) -> pd.DataFrame:
    try:
        df = pd.read_csv(path, encoding="utf-8-sig", dtype={"商品ID": "string"})
    except UnicodeDecodeError:
        df = pd.read_csv(path, encoding="gb18030")
    return prepare_data(df)


def connect_mysql(config):
    import mysql.connector
    return mysql.connector.connect(
        host=config.get("host", "127.0.0.1"), port=int(config.get("port", 3306)),
        user=config["user"], password=config["password"],
        database=config.get("database", "scraping_to_analysis"),
        charset="utf8mb4", connection_timeout=10,
    )


def warehouse_batches(config):
    try:
        with connect_mysql(config) as db, db.cursor() as cur:
            cur.execute("select batch_id from dwd_product_detail group by batch_id order by max(collected_at) desc, batch_id desc")
            return [row[0] for row in cur.fetchall()]
    except Exception:
        raise ValueError("无法读取数仓批次，请检查 MySQL 连接和 DWD 视图。") from None


def load_warehouse(config, batch):
    """同一次只读事务读取整批指标与筛选明细。"""
    try:
        with connect_mysql(config) as db, db.cursor(dictionary=True) as cur:
            db.start_transaction(consistent_snapshot=True, readonly=True)

            def query(sql):
                cur.execute(sql, (batch,))
                return cur.fetchall()

            overview = query("select * from ads_dashboard_overview where batch_id = %s")[0]
            rows = query("""
                select name as 名称, display_price as `页面展示价格（元）`, price_note as 价格说明,
                       detail_url as 商品链接, product_id as 商品ID, page_no as 页码,
                       collected_at as 采集时间, shop_name as 店铺名称, payment_text as 付款人数展示值,
                       payment_min as 付款人数展示下限, ship_region as 发货地区, brand as 品牌
                from dwd_product_detail where batch_id = %s order by ods_id
            """)
            prices = query("""
                select price_band as 价格区间, product_count as 商品数量, missing_pct as 付款信息缺失率
                from ads_price_distribution where batch_id = %s order by sort_no
            """)
            rankings = {}
            for label, view, field in [
                ("品牌", "ads_brand_ranking", "brand"),
                ("店铺", "ads_shop_ranking", "shop_name"),
                ("省级地区", "ads_region_ranking", "province"),
            ]:
                rankings[label] = pd.DataFrame(query(f"""
                    select qty_rank as 排名, {field} as {label}, product_count as 商品数,
                           share_pct as `样本占比（%）`, avg_price as 平均展示价
                    from {view} where batch_id = %s and qty_rank <= 10 order by qty_rank, {field}
                """))
    except Exception:
        raise ValueError("数仓读取失败，请检查所选批次及 03、05、06 号 SQL 视图。") from None
    if len(rows) != overview["product_count"] or sum(p["商品数量"] for p in prices) != len(rows):
        raise ValueError("DWD 明细与 ADS 汇总数量不一致，请检查批次。")
    return prepare_data(pd.DataFrame(rows)), overview, pd.DataFrame(prices), rankings


def load_mysql_data(config) -> pd.DataFrame:
    """读取清洗视图；不缓存连接，不向页面暴露连接异常的敏感内容。"""

    connection = None
    cursor = None
    try:
        connection = connect_mysql(config)
        cursor = connection.cursor()
        cursor.execute("""
            select id, name, display_price, price_note, detail_url
            from cleaned_product_snapshots order by id
        """)
        df = pd.DataFrame(cursor.fetchall(), columns=["编号", "名称", PRICE, "价格说明", "商品链接"])
    except Exception:
        raise ValueError("MySQL 读取失败，请检查本机服务、账号密码及清洗视图是否存在。") from None
    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None:
            connection.close()
    return prepare_data(df)


def prepare_data(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for col in ("品牌", "店铺名称", "发货地区"):
        if col in df:
            df[col] = df[col].fillna("未标注")
    if "付款人数展示下限" in df:
        df["付款人数展示下限"] = pd.to_numeric(df["付款人数展示下限"]).astype("Float64")
    elif "付款人数展示值" in df:
        parts = df["付款人数展示值"].astype("string").str.extract(
            r"^(\d+(?:\.\d+)?)(万?)\+?人付款$"
        )
        df["付款人数展示下限"] = pd.to_numeric(parts[0]) * np.where(parts[1].fillna("").eq("万"), 10000, 1)
    required = {"名称", PRICE, "价格说明", "商品链接"}
    if not required.issubset(df.columns):
        raise ValueError("缺少必需列：" + "、".join(sorted(required - set(df.columns))))
    if df.empty:
        raise ValueError("数据文件没有商品记录")
    df[PRICE] = pd.to_numeric(df[PRICE], errors="raise")
    if not (np.isfinite(df[PRICE]) & df[PRICE].ge(0)).all():
        raise ValueError("价格必须是非负且有限的数字，不能缺失")
    df["名称"] = df["名称"].astype("string").fillna("未命名商品")
    df["价格说明"] = df["价格说明"].astype("string").fillna("未标注")
    # 只展示 HTTP(S) 链接；不主动访问商品页面。
    df["商品链接"] = df["商品链接"].fillna("").map(
        lambda link: link if urlsplit(str(link)).scheme in {"http", "https"} else ""
    )
    df["同名待核查"] = df.duplicated(subset=["名称"], keep=False)
    df["价格区间"] = pd.cut(df[PRICE], bins=[0, 3000, 5000, 8000, np.inf], labels=LABELS, right=False)
    return df


def filter_data(df, keyword, price_range, notes, duplicates_only):
    mask = (
        df["名称"].str.contains(keyword.strip(), case=False, regex=False, na=False)
        & df[PRICE].between(*price_range)
        & df["价格说明"].isin(notes)
    )
    if duplicates_only:
        mask &= df["同名待核查"]
    return df.loc[mask].copy()
