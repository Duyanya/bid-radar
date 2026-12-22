import unittest
from unittest.mock import Mock, patch

import collector
from app import matches
from network_scope import classify_network, needs_detail
from notice_rules import notice_info, direct_suppliers


class NoticeTests(unittest.TestCase):
    def test_scope_and_search(self):
        for title in ("新疆号线国产化项目", "中国联通新疆分公司号线国产信创研发项目一期采购项目招标公告",
                      "山西移动号线资源信创改造服务采购公告", "中国电信山东分公司综合网管迁移适配项目",
                      "湖南联通宽固专业系统迭代改造项目", "辽宁联通综合资源管理系统迭代开发项目",
                      "新疆联通接入网网管信创及业务支撑研发服务采购项目"):
            self.assertTrue(classify_network(title)[0], title)
            self.assertTrue(needs_detail(title))
        for title in ("新疆移动地铁2号线广告平台开发项目", "中国移动人力资源管理系统信创改造",
                      "新疆移动号线系统配套设备直接采购", "河北联通号线系统维保服务采购"):
            self.assertFalse(classify_network(title)[0], title)
        row = dict(title="中国联通新疆分公司号线国产信创研发项目一期采购项目招标公告",region="新疆")
        for term in ("新疆号线国产化", "新疆 号线 信创", "号线国产化项目"):
            self.assertTrue(matches(row, term))
        self.assertFalse(matches(row, "山西号线国产化"))

    def test_groups(self):
        for title in ("询比公告", "采购公告", "采购需求公示", "招标公告", "采购项目变更公告"):
            self.assertEqual(notice_info(dict(title=title))["notice_group"], "tender")
        for title in ("采购结果公示", "中选结果公示", "中标候选人公示", "成交候选人公示",
                      "评审结果公示", "询比结果公告", "中选公示", "流标公告", "采购失败公示",
                      "直接采购需求公示", "直接采购信息公告", "单一来源采购公告", "成交结果公告"):
            self.assertEqual(notice_info(dict(title=title, notice_type="采购公告"))["notice_group"],
                             "result", title)
        self.assertEqual(notice_info(dict(title="项目",notice_type="采购结果"))["notice_group"], "result")
        self.assertEqual(notice_info(dict(title="项目中标结果公示",notice_type="中标候选人公示"))["notice_type"],
                         "中标结果公示")
        row = dict(title="采购需求公示", content="本项目进行直接采购，现予以公示。")
        self.assertTrue(notice_info(row)["is_direct"])
        self.assertEqual(notice_info(row)["supplier_role"], "拟采购供应商")

    def test_public_suppliers(self):
        for body in ("三、供应商名称    甲方信息有限公司", "2. 拟定直接采购供应商的名称：\n甲方信息有限公司",
                     "三、直接采购供应商\n\n甲方信息有限公司\n四、公示时间", "供应商名称：甲方信息有限\n公司"):
            self.assertEqual(direct_suppliers(body+"。\n采购人：其他信息有限公司"), "甲方信息有限公司",body)
        self.assertEqual(direct_suppliers("供应商名称：甲方信息有限公司,乙方技术有限公司"),
                         "甲方信息有限公司、乙方技术有限公司")
        self.assertEqual(collector.parse_supplier(dict(title="直接采购评审结果公示"),
                         "成交候选人：\n采购包1：甲方信息有限公司\n采购包2：乙方技术有限公司"),
                         "甲方信息有限公司、乙方技术有限公司")
        for body in ("采购人：测试信息有限公司", "招标代理机构：代理有限公司",
                     "供应商名称：详见附件。采购人：某某信息有限公司", "原供应商为某某信息有限公司"):
            self.assertIsNone(direct_suppliers(body), body)
        self.assertIsNone(collector.parse_supplier(dict(title="项目招标公告"), "供应商名称：某某信息有限公司"))

    def test_candidate_table(self):
        for body in ("1.第一成交候选人\n（1）单位名称：甲方信息有限公司\n2.第二成交候选人\n（1）单位名称：乙方技术有限公司",
                     "标包1 第一名 甲方信息有限 公司 1000\n标包1 第二名 乙方技术有限公司",
                     "排名\n成交供应商名称\n1\n甲方信息有限公司\n采购人：其他信息有限公司"):
            self.assertEqual(collector.parse_winner(body), "甲方信息有限公司")

    def test_sources(self):
        row = collector._cmcc_row(dict(name="项目", id="1", uuid="test",
                                        publishType="PROCUREMENT"), "ONE_SOURCE_PROCUREMENT")
        self.assertTrue(notice_info(row)["is_direct"])
        self.assertEqual(collector.cmcc_publish_type(row), "PROCUREMENT")
        page = Mock()
        item = dict(docTitle="云网升级项目", docId="5", id="1",
                    docTypeCode="PurchaseAnnounceBasic",securityViewCode="test")
        page.evaluate.return_value = {"data":{"pageInfo":{"list":[item]}}}
        with patch.object(collector.time,"sleep"):
            row = collector.fetch_ct(page, pages=1, types=["ow7t"])[0]
        self.assertTrue(notice_info(row)["is_direct"])
        self.assertIn("/DeclareDetails?id=5&type=2",row["url"])
        pre = collector.detail_queue([dict(title="新疆联通号线资源信创",content="已获取"),
                                      dict(title="新疆联通测试平台研发项目"),
                                      dict(title="湖南联通宽固专业系统迭代改造直接采购公示")],1)
        self.assertIn("直接采购", pre[0]["title"])


if __name__ == "__main__":
    unittest.main()
