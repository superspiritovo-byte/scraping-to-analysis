-- 只读分析：从清洗视图读取，原始表保持不变
use scraping_to_analysis;

-- 样本中低于 5000 元的占比，不代表市场份额或需求
select count(*) as 样本数量,
       sum(display_price < 5000) as 低于5000元数量,
       round(sum(display_price < 5000) / count(*) * 100, 2) as 占比百分数
from cleaned_product_snapshots;

-- MySQL 8 窗口函数计算中位数，与 Excel MEDIAN / pandas median 核对
with ordered_prices as (
    select display_price,
           row_number() over (order by display_price, id) as rn,
           count(*) over () as total
    from cleaned_product_snapshots
), statistics as (
    select avg(display_price) as mean_price,
           avg(case when rn in (floor((total + 1) / 2), floor((total + 2) / 2))
                    then display_price end) as median_price
    from ordered_prices
)
select round(mean_price, 2) as 平均展示价,
       round(median_price, 2) as 中位展示价,
       round((mean_price / median_price - 1) * 100, 2) as 均价高于中位数百分比
from statistics;
