-- 第 1 课：保存采集脚本导出的商品明细，不修改原来的 50 条练习数据。
-- 每行对应一个批次中的一个商品。来源 csv 已经按商品 id 去重。
use scraping_to_analysis;

create table if not exists ods_product_snapshots (
    -- 数据库内部行号，和淘宝商品编号分开保存
    id bigint unsigned auto_increment primary key,
    -- 使用来源文件名（不含扩展名）标识批次，如 chrome_20261219_171204
    batch_id varchar(128) not null,

    -- 以下 12 列与 csv 表头顺序一致。原始展示值保留为文本，下一层再转换。
    name text not null,                     -- 名称
    display_price_raw varchar(64),          -- 页面展示价格（元）
    price_note varchar(255),                -- 价格说明，允许为空
    detail_url text,                        -- 商品链接
    product_id varchar(64) not null,        -- 商品 id，作为标识符保存
    page_no int unsigned,                   -- 首次出现的页码
    keyword varchar(255),                   -- 搜索关键词
    collected_at datetime,                  -- 页面采集时间
    shop_name varchar(255),                 -- 店铺名称
    payment_text varchar(128),              -- 付款人数展示值，如 1000+人付款
    ship_region varchar(255),               -- 发货地区，保留页面原文
    brand varchar(128),                     -- 采集脚本推断的品牌，含待核查

    -- 导入时间由数据库记录。同一商品可以出现在不同批次中。
    imported_at datetime not null default current_timestamp,
    unique key uk_batch_product (batch_id, product_id)
) engine=innodb default charset=utf8mb4;

-- 核对表结构。12 个来源字段加 3 个管理字段，共 15 列。
describe ods_product_snapshots;

-- 首次建表后尚未导入数据，结果应为 0。
select count(*) as 记录总数 from ods_product_snapshots;

-- 查看每个批次的数据情况
select
    batch_id as 批次编号,
    count(*) as 记录总数,
    count(distinct product_id) as 不同商品数,
    count(distinct page_no) as 采集页数
from scraping_to_analysis.ods_product_snapshots
group by batch_id;

-- 查看前10条原始商品记录
select
    id as 编号,
    name as 商品名称,
    display_price_raw as 原始价格,
    payment_text as 付款人数,
    shop_name as 店铺名称,
    ship_region as 发货地区,
    brand as 品牌
from scraping_to_analysis.ods_product_snapshots
order by id
limit 10;