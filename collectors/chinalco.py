# -*- coding: utf-8 -*-
"""中铝集团（驰宏锌锗）采购公告采集器。

用户入口：https://chxz.chinalco.com.cn/gywm/gsgg/

该站为静态 CMS，公告以 PDF 附件形式挂在主栏目下，列表页可直接解析：
  /gywm/gsgg/            第 1 页
  /gywm/gsgg/index_1.html 第 2 页
  /gywm/gsgg/index_N.html 第 N+1 页
每条 <li> 含 <span class="mhide">YYYY-MM-DD</span> 与 <a href="...pdf">标题</a>。

正文是 PDF 原件，不引入额外解析依赖，content 保存标题与公告摘要，
detail_url 直接指向官方 PDF，用户点开即可查看完整招标文件。
"""
import re
import logging
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .base import BaseCollector

logger = logging.getLogger(__name__)

BASE = "https://chxz.chinalco.com.cn/gywm/gsgg/"


class ChinalcoCollector(BaseCollector):
    name = "chinalco"
    description = "中铝集团·驰宏锌锗采购公告"

    def __init__(self, delay=0.4, use_proxy=False, retries=2, **kwargs):
        super().__init__(delay=delay, use_proxy=use_proxy, retries=retries)

    @staticmethod
    def _classify(title):
        if any(k in title for k in ("候选人", "评标结果")):
            return "候选人公示"
        if any(k in title for k in ("结果公示", "成交", "中选", "中标", "成交通知书")):
            return "中标信息"
        if any(k in title for k in ("变更", "澄清", "更正", "补遗")):
            return "招标变更"
        if any(k in title for k in ("询价函", "询比", "比选", "竞价", "采购函", "采购文件", "采购公告")):
            return "招标公告"
        return "招标公告"

    @staticmethod
    def _guess_province(title):
        if any(k in title for k in ("呼伦贝尔", "内蒙古", "新巴尔虎", "根河")):
            return "内蒙古"
        if any(k in title for k in ("云南", "永昌", "彝良", "驰宏", "曲靖", "昭通", "会泽")):
            return "云南"
        return ""

    @staticmethod
    def _guess_city(title):
        for c in ("曲靖", "昭通", "会泽", "彝良", "昆明", "呼伦贝尔", "根河"):
            if c in title:
                return c
        return ""

    def _parse_list(self, html, page_url):
        soup = BeautifulSoup(html, "html.parser")
        out = []
        for li in soup.select("ul.list li, ul.list2 li, li"):
            a = li.find("a", href=True)
            if not a or ".pdf" not in a["href"].lower():
                continue
            title = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
            if len(title) < 6:
                continue
            span = li.find("span", class_="mhide")
            date = ""
            if span:
                m = re.search(r"20\d{2}-\d{2}-\d{2}", span.get_text(" ", strip=True))
                date = m.group(0) if m else ""
            if not date:
                m = re.search(r"(20\d{6})", a["href"])
                if m:
                    d = m.group(1)
                    date = f"{d[:4]}-{d[4:6]}-{d[6:8]}"
            out.append((title, urljoin(page_url, a["href"]), date))
        # 同一页可能因宽松选择器重复，按 URL 去重
        seen, rows = set(), []
        for t, u, d in out:
            if u not in seen:
                seen.add(u)
                rows.append((t, u, d))
        return rows

    def collect(self, pages=3, **kwargs):
        """采集公告。pages 为列表页数（首页 + index_1..index_{pages-1}）。"""
        pages = max(1, int(pages))
        candidates = []
        seen = set()
        for p in range(pages):
            url = BASE if p == 0 else urljoin(BASE, f"index_{p}.html")
            try:
                resp = self.fetch(url, timeout=20, verify=False)
                resp.encoding = "utf-8"
            except Exception as exc:
                logger.warning("中铝列表失败 %s: %s", url, exc)
                continue
            for title, detail_url, date in self._parse_list(resp.text, url):
                if detail_url in seen:
                    continue
                seen.add(detail_url)
                candidates.append((title, detail_url, date))

        items = []
        for title, detail_url, date in candidates:
            province = self._guess_province(title)
            city = self._guess_city(title)
            sid = re.sub(r"\W+", "-", detail_url.split("/")[-1])[:60]
            items.append(self.normalize({
                "source_id": f"chinalco-{sid}",
                "source_name": "中铝集团·驰宏锌锗",
                "title": title,
                "notice_type": self._classify(title),
                "province": province,
                "city": city,
                "industry": "有色冶金",
                "publish_date": date,
                "budget": "",
                "buyer": "",
                "agency": "",
                "content": (f"{title}。公告原件为 PDF，由中铝集团（驰宏锌锗）"
                            "电子采购平台发布，点击原文可下载完整采购文件。"),
                "detail_url": detail_url,
                "is_important": 0,
            }))
        return items
