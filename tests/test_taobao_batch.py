import unittest

import pandas as pd

from dashboard_data import PRICE, prepare_data
from taobao_pages import infer_brand, parse_cards


class BatchTests(unittest.TestCase):
    def test_card(self):
        source = """
        <a id="item_id_123" href="//item.taobao.com/item.htm?id=123">
          <div class="title--a">联想 <em>ThinkPad</em></div>
          <span class="priceInt--a">4,999</span><span class="priceFloat--b">.80</span>
          <span class="shopNameText--c">电脑店</span>
          <span class="procity--d">广东</span><span class="procity--d">深圳</span>
          <span class="realSales--e">1.2万+人付款</span>
        </a>"""
        row = parse_cards(source)["123"]
        self.assertEqual(row[1], "4999.80")
        self.assertEqual(row[4:], ["电脑店", "1.2万+人付款", "广东 深圳", "联想"])
        other = parse_cards(source.replace("1.2万+人付款", "500人看过"))
        self.assertEqual(other["123"][5], "")

    def test_brand_conflicts(self):
        self.assertEqual(infer_brand("联想 华硕"), "待核查")
        self.assertEqual(infer_brand("i9级笔记本电脑"), "待核查")

    def test_payment_labels(self):
        df = prepare_data(pd.DataFrame({
            "名称": "测试", PRICE: 5000, "商品链接": "", "价格说明": "",
            "付款人数展示值": ["1.2万+人付款", "26人付款", "500+人付款", None, "未知"],
        }))
        values = df["付款人数展示下限"]
        self.assertEqual(values[:3].tolist(), [12000, 26, 500])
        self.assertTrue(values[3:].isna().all())
