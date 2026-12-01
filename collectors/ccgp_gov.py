# -*- coding: utf-8 -*-
"""政府采购网主站采集器（财政部官方 www.ccgp.gov.cn）。

稳定性说明：
- 使用主站 /cggg/ 静态公告列表（中央/地方各类），非被反爬拦截的 search.ccgp.gov.cn；
- 无需密钥、无需代理、无需登录，官方公开信息，合规；
- 列表页每页 35 条，详情页给出采购单位、行政区域、预算、项目编号与正文。

分类目录（notice_type -> 列表 URL）：
  gkzb  公开招标公告
  yqzb  邀请招标公告
  jzxcs 竞争性磋商公告
  jzyd  竞争性谈判公告
  xjgg  询价公告
  zbgg  中标公告
  cgyx  采购意向
"""
import re
import logging
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .base import BaseCollector

logger = logging.getLogger(__name__)

BASE = "http://www.ccgp.gov.cn"
# 分类 -> (中央路径, 地方路径, 公告类型名)
CATEGORIES = {
    "gkzb": ("cggg/zygg/gkzb", "cggg/dfgg/gkzb", "招标公告"),
    "jzxcs": ("cggg/zygg/jzxcs", "cggg/dfgg/jzxcs", "招标公告"),
    "zbgg": ("cggg/zygg/zbgg", "cggg/dfgg/zbgg", "中标信息"),
}
NOTICE_RE = re.compile(r"href=['\"]([^'\"]*t20\d{6}_\d+\.htm)['\"][^>]*>([^<]+)</a>")


class CCGPGovCollector(BaseCollector):
    name = "ccgp_gov"
    description = "中国政府采购网（财政部官方）"

    def __init__(self, delay=0.8, use_proxy=False, retries=2, **kwargs):
        # 官方源直连稳定，默认不走代理池
        super().__init__(delay=delay, use_proxy=use_proxy, retries=retries)

    def _category_pages(self, category, pages):
        """生成列表页 URL（中央+地方，多页）。"""
        if category not in CATEGORIES:
            return []
        central, local, _ = CATEGORIES[category]
        urls = []
        for path in (central, local):
            if not path:
                continue
            for p in range(pages):
                suffix = "index.htm" if p == 0 else f"index_{p}.htm"
                urls.append(f"{BASE}/{path}/{suffix}")
        return urls

    def _parse_list(self, html, notice_type, page_url):
        """从列表页提取 (绝对URL, 标题)。相对路径基于列表页 URL。"""
        items = []
        for href, title in NOTICE_RE.findall(html):
            title = re.sub(r"\s+", " ", title).strip()
            if len(title) < 6:
                continue
            items.append((urljoin(page_url, href), title, notice_type))
        return items

    def _guess_province(self, text):
        provs = ["北京", "天津", "上海", "重庆", "河北", "山西", "辽宁", "吉林", "黑龙江",
                 "江苏", "浙江", "安徽", "福建", "江西", "山东", "河南", "湖北", "湖南",
                 "广东", "海南", "四川", "贵州", "云南", "陕西", "甘肃", "青海", "内蒙古",
                 "广西", "西藏", "宁夏", "新疆"]
        for p in provs:
            if p in text:
                return p
        return ""

    def _parse_detail(self, html, url, title, notice_type):
        """从详情页提取结构化字段。"""
        soup = BeautifulSoup(html, "html.parser")
        text = soup.get_text(" ", strip=True)
        text = re.sub(r"\s+", " ", text)

        # 表格键值：详情页字段是 <td class="title">标签</td><td>值</td>
        fields = {}
        for tr in soup.find_all("tr"):
            tds = tr.find_all("td")
            if len(tds) >= 2:
                key = tds[0].get_text(" ", strip=True)
                val = tds[1].get_text(" ", strip=True)
                if key and val and len(key) <= 20:
                    fields[key] = val

        def grab(label, maxlen=120):
            if label in fields:
                return fields[label][:maxlen]
            m = re.search(re.escape(label) + r"\s*[:：]?\s*([^\s]{1,%d})" % maxlen, text)
            return m.group(1).strip() if m else ""

        buyer = grab("采购单位") or grab("采购人")
        area = grab("行政区域")
        budget = grab("预算金额")
        project_no = grab("项目编号")
        agency = grab("代理机构名称")

        # 公告时间
        m = re.search(r"(20\d{2})年(\d{1,2})月(\d{1,2})日", text)
        pub_date = f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else ""

        # 正文：取"项目概况"之后的内容，长度适中
        content = ""
        idx = text.find("项目概况")
        if idx >= 0:
            content = text[idx:idx + 1800]
        if not content:
            m = re.search(r"一、项目基本情况(.{0,1800})", text)
            content = m.group(0) if m else text[:1200]

        # 地区：优先行政区域字段，其次正文中的"行政区域/所在地"，最后标题
        province = self._guess_province(area)
        if not province:
            m = re.search(r"行政区域\s*[:：]?\s*([\u4e00-\u9fa5]{2,8})", text)
            province = self._guess_province(m.group(1)) if m else ""
        if not province:
            province = self._guess_province(title)
        if not province:
            province = self._guess_province(text[:500])

        source_id = re.search(r"t20\d{6}_(\d+)\.htm", url)
        source_id = source_id.group(1) if source_id else url.split("/")[-1]

        return self.normalize({
            "source_id": f"ccgp-{source_id}",
            "source_name": "中国政府采购网",
            "title": title,
            "notice_type": notice_type,
            "province": province,
            "city": "",
            "industry": grab("品目", 60),
            "publish_date": pub_date,
            "budget": budget,
            "buyer": buyer,
            "agency": agency,
            "content": content,
            "detail_url": url,
            "is_important": 0,
        })

    def collect(self, categories=None, pages=2, keyword="", max_details=60, **kwargs):
        """采集真实公告。

        categories: 要采的分类 key 列表，默认公开招标+中标+采购意向
        pages: 每个分类/层级采集的列表页数
        keyword: 若给定，仅保留标题含关键词的公告（在抓详情前过滤，省请求）
        max_details: 最多抓取多少条详情（控制请求量与速度）
        """
        categories = categories or ["gkzb", "zbgg"]
        # 1) 收集列表
        candidates = []
        seen = set()
        for cat in categories:
            notice_type = CATEGORIES.get(cat, (None, None, "招标公告"))[2]
            for list_url in self._category_pages(cat, pages):
                try:
                    resp = self.fetch(list_url)
                    resp.encoding = "utf-8"
                except Exception as exc:
                    logger.warning("列表页抓取失败 %s: %s", list_url, exc)
                    continue
                for url, title, ntype in self._parse_list(resp.text, notice_type, list_url):
                    if url in seen:
                        continue
                    if keyword and keyword not in title:
                        continue
                    seen.add(url)
                    candidates.append((url, title, ntype))

        # 2) 抓详情（限量）
        items = []
        for url, title, ntype in candidates[:max_details]:
            try:
                resp = self.fetch(url)
                resp.encoding = "utf-8"
            except Exception as exc:
                logger.warning("详情页抓取失败 %s: %s", url, exc)
                continue
            try:
                item = self._parse_detail(resp.text, url, title, ntype)
                if item["title"]:
                    items.append(item)
            except Exception as exc:
                logger.warning("详情页解析失败 %s: %s", url, exc)
        return items
