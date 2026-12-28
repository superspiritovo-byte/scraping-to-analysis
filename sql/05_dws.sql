-- 第五课：每个批次独立计算。视图读取最新明细，无需重复插入。
use scraping_to_analysis;

-- 1. 按品牌汇总。保留待核查组，避免样本占比的分母缩水。
create or replace sql security invoker view dws_brand_stats as
select batch_id, coalesce(brand, '待核查') as brand,
       count(*) as product_count,
       round(avg(display_price), 2) as avg_price,
       min(display_price) as min_price,
       max(display_price) as max_price,
       count(payment_min) as payment_known_count,
       -- 分组后再把同批次各组的数量加起来，得到该批次总数。
       round(100 * count(*) / sum(count(*)) over (partition by batch_id), 2) as share_pct
from dwd_product_detail
group by batch_id, coalesce(brand, '待核查');

-- 2. 按店铺汇总。按店铺名称统计，同名店铺可能合并。
create or replace sql security invoker view dws_shop_stats as
select batch_id, coalesce(shop_name, '未标注') as shop_name,
       count(*) as product_count,
       round(avg(display_price), 2) as avg_price,
       min(display_price) as min_price,
       max(display_price) as max_price,
       count(payment_min) as payment_known_count,
       -- 分组后再把同批次各组的数量加起来，得到该批次总数。
       round(100 * count(*) / sum(count(*)) over (partition by batch_id), 2) as share_pct
from dwd_product_detail
group by batch_id, coalesce(shop_name, '未标注');

-- 3. 按发货省级地区汇总。只显示中国的记录计入省级地区未标注组。
create or replace sql security invoker view dws_region_stats as
select batch_id, coalesce(province, '未标注') as province,
       count(*) as product_count,
       round(avg(display_price), 2) as avg_price,
       min(display_price) as min_price,
       max(display_price) as max_price,
       count(payment_min) as payment_known_count,
       -- 分组后再把同批次各组的数量加起来，得到该批次总数。
       round(100 * count(*) / sum(count(*)) over (partition by batch_id), 2) as share_pct
from dwd_product_detail
group by batch_id, coalesce(province, '未标注');

-- 4. 按价格区间汇总。区间包含下限，不包含上限。异常价格单列。
create or replace sql security invoker view dws_price_stats as
with bands as (
    select batch_id, display_price, payment_min,
           case
               when display_price is null or display_price <= 0 then '价格待核查'
               when display_price < 3000 then '低于3000'
               when display_price < 5000 then '3000至不足5000'
               when display_price < 8000 then '5000至不足8000'
               else '8000及以上'
           end as price_band
    from dwd_product_detail
)
select batch_id, price_band,
       count(*) as product_count,
       round(avg(display_price), 2) as avg_price,
       min(display_price) as min_price,
       max(display_price) as max_price,
       count(payment_min) as payment_known_count,
       -- 分组后再把同批次各组的数量加起来，得到该批次总数。
       round(100 * count(*) / sum(count(*)) over (partition by batch_id), 2) as share_pct
from bands
group by batch_id, price_band;

-- 以下为查询练习。单独运行时，先执行 use 和 set 两行。
set @batch = 'chrome_20261219_171204';

-- 品牌按商品数排名。待核查不参与排名，占比仍以全批次为分母。
-- dense_rank 让相同数量并列，下一名不跳号。
select dense_rank() over (order by product_count desc) as 数量排名,
       brand as 品牌, product_count as 商品数, share_pct as 样本占比百分数, avg_price as 均价
from dws_brand_stats
where batch_id = @batch and brand <> '待核查'
order by 数量排名, brand;

-- 查看商品数最多的十个店铺名称。
select shop_name as 店铺名称, product_count as 商品数, avg_price as 均价
from dws_shop_stats
where batch_id = @batch
order by product_count desc, shop_name
limit 10;

-- 发货地反映商品页面标注的发货位置，不能推断消费者所在地。
select province as 省级地区, product_count as 商品数, share_pct as 样本占比百分数
from dws_region_stats
where batch_id = @batch
order by product_count desc, province;

-- 统计各区间有多少商品显示付款信息，明确的零人付款也算有信息。
select price_band as 价格区间, product_count as 商品数, share_pct as 样本占比百分数,
       avg_price as 均价, product_count - payment_known_count as 缺少付款信息数
from dws_price_stats
where batch_id = @batch
order by field(price_band, '低于3000', '3000至不足5000', '5000至不足8000', '8000及以上', '价格待核查');

-- 核验：每行独立对照明细层，不要把四个维度的结果相加。
select '明细' as 维度, count(*) as 商品总数, count(payment_min) as 有付款信息数
from dwd_product_detail where batch_id = @batch
union all
select '品牌', sum(product_count), sum(payment_known_count)
from dws_brand_stats where batch_id = @batch
union all
select '店铺', sum(product_count), sum(payment_known_count)
from dws_shop_stats where batch_id = @batch
union all
select '发货省级地区', sum(product_count), sum(payment_known_count)
from dws_region_stats where batch_id = @batch
union all
select '价格区间', sum(product_count), sum(payment_known_count)
from dws_price_stats where batch_id = @batch;
