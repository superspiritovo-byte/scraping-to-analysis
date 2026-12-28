-- 第 3 课：每条采集记录对应一条清洗明细，保留不同批次的价格历史。
-- 视图只保存查询规则，导入新的 ods 批次后，查询时自动包含新数据。
use scraping_to_analysis;

create or replace sql security invoker view dwd_product_detail as
with cleaned as (
    -- 第一步：去掉首尾空格，将空字符串统一为 null。
    select id as ods_id, batch_id, product_id, page_no, collected_at, imported_at,
           nullif(trim(name), '') as name,
           nullif(trim(display_price_raw), '') as price_text,
           nullif(trim(price_note), '') as price_note,
           nullif(trim(detail_url), '') as detail_url,
           nullif(trim(keyword), '') as keyword,
           nullif(trim(shop_name), '') as shop_name,
           nullif(trim(payment_text), '') as payment_text,
           nullif(trim(ship_region), '') as ship_region,
           nullif(trim(brand), '') as brand
    from ods_product_snapshots
)
select ods_id, batch_id, product_id, page_no, collected_at, imported_at,
       name, brand, keyword, shop_name, detail_url, price_note,
       -- 第二步：先验证格式，再转为两位小数。异常价格保留为空，避免误算成 0 元。
       case
           when price_text regexp '^[0-9]{1,10}([.][0-9]{1,2})?$'
           then cast(price_text as decimal(12,2))
       end as display_price,
       -- 第三步：保留付款原文。带加号的数字仅表示下限，缺失与明确的零分开处理。
       payment_text,
       case
           when payment_text regexp '^[0-9]{1,12}[+]?人付款$'
           then cast(regexp_substr(payment_text, '^[0-9]+') as unsigned)
           when payment_text regexp '^[0-9]{1,8}([.][0-9]{1,4})?万[+]?人付款$'
           then cast(cast(regexp_substr(payment_text, '^[0-9]+([.][0-9]+)?')
                          as decimal(12,4)) * 10000 as unsigned)
       end as payment_min,
       -- 第四步：拆分省市。仅显示中国时不推测省市，直辖市在两列都保留。
       ship_region,
       case
           when ship_region in ('北京','上海','天津','重庆') then ship_region
           when ship_region like '% %' then substring_index(ship_region, ' ', 1)
       end as province,
       case
           when ship_region in ('北京','上海','天津','重庆') then ship_region
           when ship_region like '% %' then trim(substring(ship_region, locate(' ', ship_region) + 1))
       end as city
from cleaned;

-- 练习一：逐行对照原始层和明细层，重点观察价格、付款人数和地区。
select o.display_price_raw as 原始价格, d.display_price as 清洗价格,
       d.payment_text as 付款原文, d.payment_min as 付款人数下限,
       d.ship_region as 原始地区, d.province as 省级地区, d.city as 城市
from ods_product_snapshots as o
inner join dwd_product_detail as d on o.id = d.ods_id
where d.batch_id = 'chrome_20261219_171204'
order by d.ods_id
limit 20;

-- 练习二：count(*) 统计所有行，count(字段) 只统计该字段非空的行。
select batch_id as 批次, count(*) as 明细数, count(display_price) as 有效价格数,
       round(avg(display_price), 2) as 平均展示价,
       count(payment_min) as 可解析付款数,
       count(*) - count(payment_text) as 付款信息缺失数,
       count(payment_text) - count(payment_min) as 付款格式异常数,
       sum(payment_min = 0) as 明确零人付款数
from dwd_product_detail
group by batch_id;
