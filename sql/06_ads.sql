-- 第六课：为看板准备整批指标。交互筛选后的指标仍需从筛选后的明细计算。
use scraping_to_analysis;

-- 1. 概览卡片每批一行。中位数需要明细价格，不能对各品牌的均价再求平均。
create or replace sql security invoker view ads_dashboard_overview as
with numbered as (
    select batch_id, display_price, shop_name, brand, payment_min, province,
           -- 缺失价格排最后，位置只在有效价格范围内选取。
           row_number() over (
               partition by batch_id order by display_price is null, display_price, ods_id
           ) as pos,
           count(display_price) over (partition by batch_id) as n
    from dwd_product_detail
)
select batch_id, count(*) as product_count,
       round(avg(display_price), 2) as avg_price,
       -- 奇数取中间一行，偶数取中间两行的均值。
       round(avg(case when pos in (floor((n+1)/2), floor((n+2)/2))
                      then display_price end), 2) as median_price,
       min(display_price) as min_price, max(display_price) as max_price,
       count(distinct shop_name) as shop_count,
       count(distinct nullif(brand, '待核查')) as brand_count,
       count(*) - count(province) as unknown_region_count,
       count(*) - count(payment_min) as missing_payment_count
from numbered
group by batch_id;

-- 2 至 4. 每批独立排名，商品数相同则并列。沿用汇总层的全样本占比。
-- 未识别的组不参与排名，分母仍包含这些商品。
create or replace sql security invoker view ads_brand_ranking as
select batch_id, brand, product_count, share_pct, avg_price,
       dense_rank() over (partition by batch_id order by product_count desc) as qty_rank
from dws_brand_stats
where brand <> '待核查';

create or replace sql security invoker view ads_shop_ranking as
select batch_id, shop_name, product_count, share_pct, avg_price,
       dense_rank() over (partition by batch_id order by product_count desc) as qty_rank
from dws_shop_stats
where shop_name <> '未标注';

create or replace sql security invoker view ads_region_ranking as
select batch_id, province, product_count, share_pct, avg_price,
       dense_rank() over (partition by batch_id order by product_count desc) as qty_rank
from dws_region_stats
where province <> '未标注';

-- 5. 固定图表顺序，补充每个价格区间的付款信息缺失率。
create or replace sql security invoker view ads_price_distribution as
select batch_id, price_band, product_count, share_pct, avg_price,
       case price_band when '低于3000' then 1 when '3000至不足5000' then 2
                       when '5000至不足8000' then 3 when '8000及以上' then 4
                       else 5 end as sort_no,
       product_count - payment_known_count as missing_count,
       round(100 * (product_count - payment_known_count) / product_count, 2) as missing_pct
from dws_price_stats;

-- 以下练习可以一起运行。单独查询时先运行 use 和 set。
set @batch = 'chrome_20261219_171204';

-- 结果 1：看板概览
select product_count as 商品数, avg_price as 均价, median_price as 中位数,
       min_price as 最低价, max_price as 最高价, shop_count as 店铺名称数,
       brand_count as 已识别品牌数, unknown_region_count as 未标注省份数,
       missing_payment_count as 付款信息缺失数
from ads_dashboard_overview where batch_id = @batch;

-- 结果 2：发货地区前三名。保留并列，因此有时会超过三行。
select qty_rank as 排名, province as 发货地区, product_count as 商品数, share_pct as 样本占比百分数
from ads_region_ranking where batch_id = @batch and qty_rank <= 3
order by qty_rank, province;

-- 结果 3：品牌前五名
select qty_rank as 排名, brand as 品牌, product_count as 商品数, avg_price as 均价
from ads_brand_ranking where batch_id = @batch and qty_rank <= 5
order by qty_rank, brand;

-- 结果 4：店铺前十名，观察并列名次
select qty_rank as 排名, shop_name as 店铺名称, product_count as 商品数, avg_price as 均价
from ads_shop_ranking where batch_id = @batch and qty_rank <= 10
order by qty_rank, shop_name;

-- 结果 5：区间占比的分母为全批商品数，缺失率的分母为该区间商品数。
select price_band as 价格区间, product_count as 商品数, share_pct as 样本占比百分数,
       missing_count as 付款信息缺失数, missing_pct as 缺失率百分数
from ads_price_distribution where batch_id = @batch order by sort_no;
