# -*- coding: utf-8 -*-
"""中国政府采购网采集器。

说明：.ccgp.gov.cn 有频繁访问拦截，默认关闭。
启用前建议：配置代理池、将 delay 调到 3 秒以上、遵守 robots.txt 与网站条款。
"""
import re
from datetime import datetime
from bs4 import BeautifulSoup

from .base import BaseCollector


class CCGPCollector(BaseCollector):
    name = "ccgp"
    description = "中国政府采购网公告采集"

    BASE = "http://search.ccgp.gov.cn/bxsearch"

    def collect(self, keyword="", page=1, days=1, pages=1, **kwargs):
        end = datetime.now().strftime("%Y:%m:%d")
        start = datetime.fromtimestamp(
            datetime.now().timestamp() - days * 86400).strftime("%Y:%m:%d")

        items = []
        for current in range(page, page + max(1, int(pages))):
            params = {
                "searchtype": 1, "page_index": current, "kw": keyword,
                "start_time": start, "end_time": end, "timeType": 6,
                "bidSort": 0, "buyerName": "", "projectId": "", "pinMu": 0,
                "bidType": 0, "dbselect": "bidx", "displayZone": "", "zoneId": "",
                "pppStatus": 0, "agentName": "",
            }
            try:
                resp = self.fetch(self.BASE, params=params)
            except Exception as exc:
                print(f"[ccgp] 第 {current} 页采集失败: {exc}")
                break
            resp.encoding = "utf-8"
            soup = BeautifulSoup(resp.text, "html.parser")

            page_items = []
            for li in soup.select("ul.vT-srch-result-list-bid li"):
                a = li.find("a", href=True)
                if not a:
                    continue
                title = a.get_text(" ", strip=True)
                spans = li.select("span")
                pub_date = ""
                for s in spans:
                    m = re.search(r"\d{4}[-./]\d{1,2}[-./]\d{1,2}", s.get_text())
                    if m:
                        pub_date = m.group().replace("/", "-").replace(".", "-")
                        break
                if not pub_date:
                    m = re.search(r"(\d{4}-\d{2}-\d{2})", li.get_text())
                    pub_date = m.group(1) if m else datetime.now().strftime("%Y-%m-%d")
                buyer = ""
                m = re.search(r"采购人[:：]\s*([^\s<]+)", li.get_text())
                if m:
                    buyer = m.group(1)
                page_items.append(self.normalize({
                    "source_id": a["href"].split("/")[-1].split(".")[0],
                    "source_name": "中国政府采购网",
                    "title": title,
                    "notice_type": "招标公告",
                    "province": self._guess_province(title),
                    "city": "",
                    "industry": "",
                    "publish_date": pub_date,
                    "buyer": buyer,
                    "detail_url": a["href"],
                }))
            items.extend(page_items)
            if not page_items:
                break
        return items

    @staticmethod
    def _guess_province(title):
        from config import PROVINCES
        for p in PROVINCES:
            if p != "全国" and p in title:
                return p
        return ""
