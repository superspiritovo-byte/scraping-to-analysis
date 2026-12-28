-- 第十课：比较同一关键词、相同页数的两次搜索快照。
-- 由 compare_prices.py 将旧版 csv 作为 json 参数传入，不改动正式表。
with snapshots as (
    select 1 as seq, product_id, price, collected_at, name
    from json_table(%s, '$[*]' columns (
        product_id varchar(64) path '$.id',
        price decimal(12,2) path '$.price',
        collected_at datetime path '$.time',
        name text path '$.name'
    )) as old_rows
    union all
    select 2, product_id, display_price, collected_at, name
    from dwd_product_detail
    where batch_id = %s and keyword = %s and page_no <= %s
), history as (
    -- 窗口函数必须先看到两批数据，再筛选最后一次出现的行。
    select *,
           lag(price) over (partition by product_id order by seq) as previous_price,
           lag(collected_at) over (partition by product_id order by seq) as previous_time,
           row_number() over (partition by product_id order by seq desc) as rn
    from snapshots
)
select product_id as 商品编号, name as 商品名称,
       case when seq = 1 then collected_at else previous_time end as 上次时间,
       case when seq = 2 then collected_at end as 本次时间,
       case when seq = 1 then price else previous_price end as 上次价格,
       case when seq = 2 then price end as 本次价格,
       price - previous_price as 价差,
       round(100 * (price - previous_price) / nullif(previous_price, 0), 2) as 变化率百分数,
       case when seq = 1 then '仅上次出现'
            when previous_time is null then '仅本次出现'
            when previous_price is null or price is null then '价格缺失'
            when price > previous_price then '涨价'
            when price < previous_price then '降价'
            else '价格不变' end as 对比结果
from history where rn = 1
order by abs(price - previous_price) desc, product_id
