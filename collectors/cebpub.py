# -*- coding: utf-8 -*-
"""中国招标投标公共服务平台采集器（www.cebpubservice.com）。

用户入口：https://www.cebpubservice.com/

重要说明（合规与可行性）：
- 平台的「全国招标公告公示」检索页 bulletin.cebpubservice.com/xxfbcmses/search/
  bulletin.html 由阿里云 WAF + VAPTCHA 滑块人机验证保护，直连返回 405/验证页；
  自动化绕过人机验证不在本项目范围内，因此不采集该检索页。
- 本采集器采集该平台**公开、无需验证**的静态栏目（平台公告、行业动态/通知），
  这些是官方发布的真实公告，标题、发布日期、正文与原文链接完整可点开。
- 若将来平台开放免验证的公告 API，可在 ENDPOINTS 中补充，无需改动其他模块。

栏目：
  /monitorindustry/observe/index.shtml     平台公告 / 行业监督通知
  /monitorindustry/monitorplat/index.shtml 平台动态 / 会议培训通知
"""
import re
import logging
from datetime import datetime
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .base import BaseCollector

logger = logging.getLogger(__name__)

BASE = "https://www.cebpubservice.com"
COLUMNS = [
    ("/monitorindustry/observe/index.shtml", "平台公告"),
    ("/monitorindustry/monitorplat/index.shtml", "行业动态"),
]


class CEBPubCollector(BaseCollector):
    name = "cebpub"
    description = "中国招标投标公共服务平台"

    def __init__(self, delay=0.45, use_proxy=False, retries=2, **kwargs):
        super().__init__(delay=delay, use_proxy=use_proxy, retries=retries)

    @staticmethod
    def _date_from_url(url):
        m = re.search(r"/(20\d{2})/(\d{2})/", url)
        if m:
            return f"{m.group(1)}-{m.group(2)}-01"
        return ""

    def _parse_list(self, html, page_url, column):
        soup = BeautifulSoup(html, "html.parser")
        out = []
        for a in soup.select("a[href]"):
            href = a["href"]
            if ".shtml" not in href.lower():
                continue
            title = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
            if len(title) < 10:
                continue
            # 排除纯栏目导航链接（指向 index.shtml）
            if href.rstrip("/").endswith("index.shtml"):
                continue
            out.append((title, urljoin(page_url, href), column))
        seen, rows = set(), []
        for t, u, c in out:
            if u not in seen:
                seen.add(u)
                rows.append((t, u, c))
        return rows

    def _parse_detail(self, html, url):
        """平台公告正文多为整张图片，提取图片绝对链接而非文字。"""
        soup = BeautifulSoup(html, "html.parser")
        text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))
        m = re.search(r"时间\s*[:：]\s*(20\d{2}-\d{2}-\d{2})", text)
        date = m.group(1) if m else self._date_from_url(url)

        imgs = []
        for img in soup.select("img[src]"):
            src = urljoin(url, img["src"])
            low = src.lower()
            # 只保留正文配图（栏目图片目录），排除站点导航/装饰图片
            if "/images/monitorindustry/" not in low and "/upload" not in low:
                continue
            if any(k in low for k in ("logo", "icon", "btn", "ewm", "qrcode", "banner")):
                continue
            if any(low.endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".gif")):
                if src not in imgs:
                    imgs.append(src)

        parts = [f"发布时间：{date}。来源：中国招标投标公共服务平台。"]
        if imgs:
            parts.append(f"公告正文以图片形式发布（共 {len(imgs)} 张），原文图片：")
            parts.extend(imgs[:6])
        else:
            idx = text.find("时间")
            tail = text[idx:idx + 1500] if idx >= 0 else text[:1200]
            cut = tail.find("上一篇")
            if cut > 0:
                tail = tail[:cut]
            parts.append(tail.strip())
        return {"publish_date": date, "content": "\n".join(parts)}

    def collect(self, max_details=20, **kwargs):
        """采集平台公开栏目公告。"""
        candidates = []
        seen = set()
        for path, column in COLUMNS:
            url = urljoin(BASE, path)
            try:
                resp = self.fetch(url, timeout=25, verify=False)
                resp.encoding = "utf-8"
            except Exception as exc:
                logger.warning("中招公共服务平台栏目失败 %s: %s", path, exc)
                continue
            for title, detail_url, col in self._parse_list(resp.text, url, column):
                if detail_url in seen:
                    continue
                seen.add(detail_url)
                candidates.append((title, detail_url, col))

        items = []
        for idx, (title, detail_url, column) in enumerate(candidates):
            detail = {}
            if idx < max_details:
                try:
                    resp = self.fetch(detail_url, timeout=25, verify=False)
                    resp.encoding = "utf-8"
                    detail = self._parse_detail(resp.text, detail_url)
                except Exception as exc:
                    logger.debug("中招公共服务平台正文失败 %s: %s", detail_url, exc)
            sid = re.search(r"/(\d+)\.shtml", detail_url)
            sid = sid.group(1) if sid else detail_url.split("/")[-1]
            items.append(self.normalize({
                "source_id": f"cebpub-{sid}",
                "source_name": "中国招标投标公共服务平台",
                "title": title,
                "notice_type": "行业公告",
                "province": "",
                "city": "",
                "industry": "招标投标",
                "publish_date": detail.get("publish_date") or self._date_from_url(detail_url)
                               or datetime.now().strftime("%Y-%m-%d"),
                "budget": "",
                "buyer": "",
                "agency": "",
                "content": detail.get("content") or f"{title}（{column}，来源：中国招标投标公共服务平台）",
                "detail_url": detail_url,
                "is_important": 0,
            }))
        return items
