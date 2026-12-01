# -*- coding: utf-8 -*-
"""全国公共资源交易平台采集器（骨架）。

平台接口不稳定且可能变更，默认关闭。接入时按实际接口调整 API_URL 与 parse 逻辑。
"""
import json
from datetime import datetime

from .base import BaseCollector


class GGZYCollector(BaseCollector):
    name = "ggzy"
    description = "全国公共资源交易平台公告采集"

    API_URL = "https://deal.ggzy.gov.cn/ds/deal/dealList_find.jsp"

    def collect(self, keyword="", page=1, pages=1, **kwargs):
        items = []
        for current in range(page, page + max(1, int(pages))):
            payload = {
                "TIMEBEGIN": (datetime.now().strftime("%Y-%m-%d")),
                "TIMEEND": (datetime.now().strftime("%Y-%m-%d")),
                "DEALTYPE": "", "SOURCE": "", "ISBID": "", "REGION": "",
                "keyWord": keyword, "pageNum": current, "pageSize": 20,
            }
            try:
                data = self.fetch_json(self.API_URL, method="post", data=payload)
            except Exception:
                break

            rows = data.get("data", []) if isinstance(data, dict) else data
            if isinstance(rows, dict):
                rows = rows.get("rows", rows.get("list", []))

            page_items = []
            for row in rows:
                title = row.get("TITLE") or row.get("title") or ""
                if not title:
                    continue
                pub = (row.get("TIME") or row.get("publishDate") or
                       datetime.now().strftime("%Y-%m-%d"))
                pub = str(pub)[:10].replace("/", "-")
                page_items.append(self.normalize({
                    "source_id": str(row.get("ID") or row.get("id") or title)[:64],
                    "source_name": "全国公共资源交易平台",
                    "title": title,
                    "notice_type": self._map_type(row.get("DEALTYPE", "")),
                    "province": row.get("REGION", ""),
                    "city": row.get("CITY", ""),
                    "industry": "",
                    "publish_date": pub,
                    "detail_url": row.get("URL", ""),
                }))
            items.extend(page_items)
            if not page_items:
                break
        return items

    @staticmethod
    def _map_type(raw):
        mapping = {"1": "招标公告", "2": "中标信息", "3": "招标变更"}
        return mapping.get(str(raw), "招标公告")
