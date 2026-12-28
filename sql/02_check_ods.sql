-- 第 2 课：核对每个批次的行数、不同商品数、实际覆盖页数
select batch_id as 批次编号,
       count(*) as 记录数,
       count(distinct product_id) as 不同商品数,
       count(distinct page_no) as 采集页数
from scraping_to_analysis.ods_product_snapshots
group by batch_id
order by batch_id desc;

-- 查看原始字段，付款人数中的加号、万等字符应保留
select product_id, name, display_price_raw, payment_text, brand, page_no
from scraping_to_analysis.ods_product_snapshots
where batch_id = 'chrome_20261219_171204'
order by id
limit 5;
