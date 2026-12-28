-- 第四课：只查询，不修改数据。每次打开新连接时先执行下面两行。
use scraping_to_analysis;
set @batch = 'chrome_20261219_171204';

-- 1. 核对行数和身份。两边总数相同，也可能同时漏了一条、多了一条。
-- 用原始行号和商品 id 一起匹配，分别检查两个方向。
with raw_rows as (
    select id, product_id from ods_product_snapshots where batch_id = @batch
), details as (
    select ods_id, product_id from dwd_product_detail where batch_id = @batch
)
select
    (select count(*) from raw_rows) as 原始行数,
    count(*) as 明细行数,
    count(distinct product_id) as 不同商品数,
    count(*) - count(distinct product_id) as 批次内重复行数,
    (select count(*) from raw_rows o
     left join details d on o.id = d.ods_id and o.product_id = d.product_id
     where d.ods_id is null) as 原始未匹配,
    (select count(*) from details d
     left join raw_rows o on d.ods_id = o.id and d.product_id = o.product_id
     where o.id is null) as 明细未匹配
from details;

-- 2. 区分字段缺失、转换失败和有效的零。每列独立统计，不能直接相加。
select count(*) - count(name) as 缺少名称,
       count(*) - count(display_price) as 无有效价格,
       count(case when display_price <= 0 then 1 end) as 非正价格,
       count(*) - count(payment_text) as 缺少付款信息,
       count(payment_text) - count(payment_min) as 付款文本无法解析,
       count(case when payment_min = 0 then 1 end) as 明确零人付款,
       count(case when brand is null or brand = '待核查' then 1 end) as 品牌待核查,
       count(*) - count(city) as 未细分到城市
from dwd_product_detail
where batch_id = @batch;

-- 3. 同名不代表同一商品。用不同商品 id 的数量筛选，再比较价格。
select name as 商品名称, count(distinct product_id) as 不同商品数,
       min(display_price) as 最低展示价, max(display_price) as 最高展示价,
       max(display_price) - min(display_price) as 价差
from dwd_product_detail
where batch_id = @batch and name is not null
group by name
having count(distinct product_id) > 1
order by 价差 desc, 商品名称;

-- 4. 抽查最低价的 10 条，核对是否有配件、租赁或不同配置。只核查，不直接删除。
select product_id as 商品编号, name as 商品名称, display_price as 展示价,
       price_note as 价格说明, shop_name as 店铺名称, detail_url as 商品链接
from dwd_product_detail
where batch_id = @batch and display_price is not null
order by display_price, ods_id
limit 10;
