"""运行 python taobao_pages.py --keyword 笔记本电脑 --pages 2。"""
import argparse
import csv
import re
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode, urljoin, urlsplit

from lxml import html
from playwright.sync_api import sync_playwright, Error

CARD = 'a[id^="item_id_"], a[class*="doubleCardWrapper"]'
EXTRA_FIELDS = ['店铺名称', '付款人数展示值', '发货地区', '品牌']
BRANDS = {
    '联想': '联想|lenovo|thinkpad|thinkbook', '华硕': '华硕|asus|玩家国度|rog(?=[^a-z]|$)',
    '机械革命': '机械革命|mechrevo', '机械师': '机械师|machenike',
    '惠普': '惠普|(?<![a-z])hp(?![a-z])', '戴尔': '戴尔|dell|alienware|外星人',
    '苹果': '苹果|macbook|apple', '华为': '华为|huawei|matebook',
    '小米': '小米|红米|xiaomi|redmi', '荣耀': '荣耀|honor',
    '宏碁': '宏碁|宏基|acer', '神舟': '神舟|hasee', '微星': '微星|(?<![a-z])msi(?![a-z])',
    '雷神': '雷神|thunderobot', '雷蛇': '雷蛇|razer', '微软': '微软|surface',
    '三星': '三星|samsung', '七彩虹': '七彩虹|colorful', '技嘉': '技嘉|gigabyte',
}


def infer_brand(title):
    # 标题只提供线索，多个候选或没有命中均保留待核查。
    matches = [brand for brand, rule in BRANDS.items() if re.search(rule, title, re.I)]
    return matches[0] if len(matches) == 1 else '待核查'


def parse_cards(source):
    root = html.fromstring(source)
    rows = {}
    for card in root.xpath('//a[starts-with(@id,"item_id_") or contains(@class,"doubleCardWrapper")]'):
        def field(prefix):
            nodes = card.xpath('.//*[contains(@class,$part)]', part=prefix + '--')
            return ' '.join(nodes[0].text_content().split()) if nodes else ''

        key = card.get('id', '').removeprefix('item_id_')
        name = field('title')
        price = (field('priceInt') + field('priceFloat')).replace(',', '').rstrip('.')
        href = urljoin('https://s.taobao.com/', card.get('href') or '')
        if not key.isdecimal() or not name or not re.fullmatch(r'\d+(?:\.\d{1,2})?', price):
            continue
        if not (urlsplit(href).hostname or '').endswith(('.taobao.com', '.tmall.com')):
            continue
        regions = card.xpath('.//*[contains(@class,"procity--")]')
        area = ' '.join(' '.join(node.text_content().split()) for node in regions).strip()
        sales = field('realSales')
        rows[key] = [name, price, field('priceDesc'), href, field('shopNameText'),
                     sales if '人付款' in sales else '', area, infer_brand(name)]
    return rows


def collect(page, keyword, limit, output):
    seen = set()
    for number in range(1, limit + 1):
        if number == 1:
            query = urlencode({'q': keyword, 'page': 1})
            page.goto('https://s.taobao.com/search?' + query, wait_until='domcontentloaded', timeout=45000)
        else:
            page.get_by_role('button', name=f'下一页，当前第{number-1}页', exact=True).click()
            page.get_by_role('button', name=f'下一页，当前第{number}页', exact=True).wait_for(timeout=45000)
        print(f'第 {number} 页，若提示登录或验证，请在浏览器中手动完成。', flush=True)
        try:
            # 等待用户完成登录，关闭窗口即可取消。
            page.locator(CARD).first.wait_for(state='attached', timeout=0)
        except Error as exc:
            if page.is_closed():
                raise SystemExit('窗口已关闭，采集停止。')
            raise SystemExit(f'等待商品时出错：{exc}')
        # 滚动加载后再取整页，避免只读首屏。
        for _ in range(30):
            bottom = page.evaluate('''() => {
                window.scrollBy(0, innerHeight * 0.9);
                return innerHeight + scrollY >= document.documentElement.scrollHeight - 5;
            }''')
            page.wait_for_timeout(550)
            if bottom and page.evaluate('innerHeight + scrollY >= document.documentElement.scrollHeight - 5'):
                break
        rows = parse_cards(page.content())
        fresh = rows.keys() - seen
        if not fresh:
            raise SystemExit('页面无有效新商品，已停止，之前的结果保留。')
        with output.open('a', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            if not seen:
                writer.writerow(['名称', '页面展示价格（元）', '价格说明', '商品链接', '商品ID', '页码', *EXTRA_FIELDS])
            for key, fields in rows.items():
                if key in fresh:
                    writer.writerow([*fields[:4], key, number, *fields[4:]])
        seen.update(fresh)
        print(f'第 {number} 页新增 {len(fresh)} 条，累计 {len(seen)} 条。{output}', flush=True)
        if number < limit:
            time.sleep(3)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--keyword', default='笔记本电脑')
    parser.add_argument('--pages', type=int, default=2)
    args = parser.parse_args()
    if not 1 <= args.pages <= 100:
        parser.error('页数须在 1 到 100 之间')
    dest = Path(__file__).resolve().parent / 'outputs' / 'taobao'
    dest.mkdir(parents=True, exist_ok=True)
    output = dest / datetime.now().strftime('products_%Y%m%d_%H%M%S_%f.csv')
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=False)
        try:
            collect(browser.new_page(), args.keyword, args.pages, output)
        finally:
            browser.close()
