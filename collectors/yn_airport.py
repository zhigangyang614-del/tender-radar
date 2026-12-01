# -*- coding: utf-8 -*-
"""云南航空产业投资集团（云南机场集团）电子交易平台采购公告采集器。

用户入口：
  https://hc.ynairport.com/ynjccms//category/purchaseListNew.html?dates=300&categoryId=2&tenderMethod=00&page=1

说明：purchaseListNew.html 的列表由前端 JS 异步填充，服务端 HTML 中无公告条目；
同站静态列表页 otherBulletinList.html 使用同一套后端数据，返回完整可解析的
公告列表（标题、发布日期、详情链接），因此以它作为等价采集入口。

详情链接形如：
  https://hc.ynairport.com/sdny_bulletin/2026-12-01/4919335.html
详情页正文为内嵌 PDF 阅读器，静态 HTML 仅含标题与框架，故 content 保存标题摘要，
detail_url 指向官方详情页，用户点开即可查看/下载公告正文 PDF。
"""
import re
import logging
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .base import BaseCollector

logger = logging.getLogger(__name__)

BASE = "https://hc.ynairport.com/ynjccms//category/otherBulletinList.html"
PORTAL_ENTRY = "https://hc.ynairport.com/ynjccms//category/purchaseListNew.html?dates=300&categoryId=2&tenderMethod=00&page=1"

YN_CITIES = [
    "昆明", "沧源", "普洱", "思茅", "文山", "红河", "蒙自", "保山", "腾冲",
    "丽江", "西双版纳", "景洪", "大理", "德宏", "芒市", "昭通", "迪庆", "香格里拉",
    "临沧", "楚雄", "曲靖", "玉溪", "版纳", "泸西", "弥勒",
]


class YNAirportCollector(BaseCollector):
    name = "yn_airport"
    description = "云南航空产业投资集团电子交易平台"

    def __init__(self, delay=0.4, use_proxy=False, retries=2, **kwargs):
        super().__init__(delay=delay, use_proxy=use_proxy, retries=retries)

    @staticmethod
    def _classify(title):
        if any(k in title for k in ("候选人", "评标结果")):
            return "候选人公示"
        if any(k in title for k in ("结果公告", "成交", "中标", "中选", "失败公告", "终止")):
            return "中标信息"
        if any(k in title for k in ("变更", "澄清", "更正", "补遗", "延期")):
            return "招标变更"
        return "招标公告"

    @staticmethod
    def _guess_city(title):
        for c in YN_CITIES:
            if c in title:
                return c
        return ""

    def _parse_list(self, html, page_url):
        soup = BeautifulSoup(html, "html.parser")
        out = []
        for a in soup.select("a[href]"):
            href = a["href"]
            if "sdny_bulletin" not in href:
                continue
            raw = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
            m = re.search(r"(20\d{2}-\d{2}-\d{2})", raw)
            date = m.group(1) if m else ""
            title = raw.replace(date, "").strip() if date else raw
            if len(title) < 6:
                continue
            if href.startswith("//"):
                href = "https:" + href
            out.append((title, urljoin(page_url, href), date))
        seen, rows = set(), []
        for t, u, d in out:
            if u not in seen:
                seen.add(u)
                rows.append((t, u, d))
        return rows

    def collect(self, pages=3, **kwargs):
        """采集招标公告列表。pages 为翻页数（每页 8 条）。"""
        pages = max(1, int(pages))
        candidates = []
        seen = set()
        for p in range(1, pages + 1):
            url = (f"{BASE}?goSearch=&categoryId=2&tabName=招标公告&page={p}")
            try:
                resp = self.fetch(url, timeout=20, verify=False)
                resp.encoding = "utf-8"
            except Exception as exc:
                logger.warning("云南机场列表失败 p%s: %s", p, exc)
                continue
            for title, detail_url, date in self._parse_list(resp.text, url):
                if detail_url in seen:
                    continue
                seen.add(detail_url)
                candidates.append((title, detail_url, date))

        items = []
        for title, detail_url, date in candidates:
            sid = re.search(r"/(\d+)\.html", detail_url)
            sid = sid.group(1) if sid else detail_url.split("/")[-1]
            items.append(self.normalize({
                "source_id": f"ynairport-{sid}",
                "source_name": "云南机场集团采购平台",
                "title": title,
                "notice_type": self._classify(title),
                "province": "云南",
                "city": self._guess_city(title),
                "industry": "民航机场",
                "publish_date": date,
                "budget": "",
                "buyer": "",
                "agency": "",
                "content": (f"{title}。由云南航空产业投资集团电子交易平台发布，"
                            "公告正文以 PDF 附件形式提供，点击原文可查看详情。"),
                "detail_url": detail_url,
                "is_important": 0,
            }))
        return items
