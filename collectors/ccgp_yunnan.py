# -*- coding: utf-8 -*-
"""云南省政府采购网采集器（www.ccgp-yunnan.gov.cn，云南省财政厅）。

用户提供的入口：
  http://www.ccgp-yunnan.gov.cn/page/procurement/procurementList.html

抓取策略（合规、稳定、免密钥）：
- 列表页 procurementList.html 的 bootgrid 接口
  /api/procurement/Procurement.gghtMoreList.svc 带滑块行为验证码，服务端返回 406，
  不适合无人值守采集；改用首页公开接口
  /api/firstpage/firstpage.gghtlist.svc（无验证码，官方首页同款数据）。
- 接口按 LEVEL(1 省级 / 2 州市县) × TYPE(1 采购公告 / 2 结果公告 /
  5 成交公告 / 9 采购意向 / 6 合同公告) 返回近期公告。
- 正文抓 /ggInfo.html?bulletin_id=...（静态页面，含采购单位、预算、代理机构、
  项目编号与完整公告正文）；对外详情链接用 /ggmxinfo.html?bulletinid=...
  （官方详情页，含公告进度与相关公告，用户可点开查看）。
"""
import re
import logging
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .base import BaseCollector

logger = logging.getLogger(__name__)

BASE = "http://www.ccgp-yunnan.gov.cn"
LIST_API = BASE + "/api/firstpage/firstpage.gghtlist.svc"

# TYPE -> (站内公告类型, 说明)
TYPE_MAP = {
    "1": ("招标公告", "采购公告"),
    "2": ("中标信息", "结果公告"),
    "5": ("中标信息", "成交公告"),
    "9": ("采购意向", "采购意向公开"),
    "6": ("中标信息", "合同公告"),
}
LEVELS = {"1": "省级", "2": "州市县"}

YN_CITIES = [
    "昆明", "曲靖", "玉溪", "保山", "昭通", "丽江", "普洱", "临沧", "楚雄",
    "红河", "文山", "西双版纳", "大理", "德宏", "怒江", "迪庆", "呈贡",
    "安宁", "五华", "盘龙", "官渡", "西山", "晋宁", "富民", "宜良", "嵩明",
    "石林", "禄劝", "寻甸", "东川", "弥勒", "个旧", "开远", "蒙自", "大理市",
]


class CCGPYunnanCollector(BaseCollector):
    name = "ccgp_yunnan"
    description = "云南省政府采购网（云南省财政厅）"

    def __init__(self, delay=0.35, use_proxy=False, retries=2, **kwargs):
        # 官方源直连稳定，默认不走代理池
        super().__init__(delay=delay, use_proxy=use_proxy, retries=retries)

    @staticmethod
    def _clean_title(title):
        """首页接口标题带 `项目编号:标题` 前缀，去掉纯编号部分。"""
        title = re.sub(r"\s+", " ", (title or "")).strip()
        m = re.match(r"^([A-Za-z0-9][A-Za-z0-9\-_]{5,}):\s*(.+)$", title)
        if m:
            return m.group(2).strip()
        return title

    @staticmethod
    def _guess_city(text):
        for c in YN_CITIES:
            if c in text:
                return c
        return ""

    @staticmethod
    def _classify(title, default_type):
        if any(k in title for k in ("采购意向", "意向公开")):
            return "采购意向"
        if any(k in title for k in ("更正", "变更", "澄清", "补遗", "答疑")):
            return "招标变更"
        if any(k in title for k in ("终止", "废标", "流标", "失败公告")):
            return "招标变更"
        if any(k in title for k in ("候选人", "评标结果")):
            return "候选人公示"
        if any(k in title for k in ("结果公告", "成交公告", "中标公告", "中标结果", "合同公告")):
            return "中标信息"
        return default_type

    def _fetch_list(self, level, typ):
        """调用首页公开接口。"""
        resp = self.fetch(LIST_API, method="post",
                          data={"LEVEL": level, "TYPE": typ},
                          timeout=20, verify=False)
        data = resp.json()
        if str(data.get("code", "")) not in ("1", "0", ""):
            logger.warning("云南政采接口返回异常 code=%s", data.get("code"))
            return []
        return data.get("data") or []

    def _parse_detail(self, html):
        """解析 /ggInfo.html 正文页。"""
        soup = BeautifulSoup(html, "html.parser")
        text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))

        fields = {}
        for tr in soup.find_all("tr"):
            tds = tr.find_all("td")
            if len(tds) >= 2:
                k = tds[0].get_text(" ", strip=True)
                v = tds[1].get_text(" ", strip=True)
                if k and v and len(k) <= 20:
                    fields[k] = v

        def grab(label, maxlen=100):
            if label in fields:
                return fields[label][:maxlen]
            m = re.search(re.escape(label) + r"\s*[:：]?\s*([^\s]{1,%d})" % maxlen, text)
            return m.group(1).strip() if m else ""

        buyer = grab("采购单位") or grab("采购人")
        agency = grab("代理机构名称") or grab("代理机构")
        budget = grab("预算金额")
        project_no = grab("项目编号")

        content = ""
        m = re.search(r"一、项目基本情况(.{0,2000})", text)
        if m:
            content = "一、项目基本情况" + m.group(1)
        if not content:
            idx = text.find("项目概况")
            content = text[idx:idx + 1800] if idx >= 0 else text[:1200]
        return {
            "buyer": buyer, "agency": agency, "budget": budget,
            "project_no": project_no, "content": content.strip(),
        }

    def collect(self, levels=None, types=None, max_details=24, **kwargs):
        """采集云南省政府采购网近期公告。

        levels: 层级列表，默认 ["1", "2"]
        types: 公告类型列表，默认 ["1", "2", "9"]
        max_details: 最多抓取多少条正文（控制请求量）
        """
        levels = levels or ["1", "2"]
        types = types or ["1", "2", "9"]

        candidates = []
        seen = set()
        for level in levels:
            for typ in types:
                try:
                    rows = self._fetch_list(str(level), str(typ))
                except Exception as exc:
                    logger.warning("云南政采列表失败 LEVEL=%s TYPE=%s: %s", level, typ, exc)
                    continue
                default_type = TYPE_MAP.get(str(typ), ("招标公告", ""))[0]
                for row in rows:
                    bid = str(row.get("BULLETIN_ID") or "").strip()
                    raw_title = row.get("BULLETINTITLE") or ""
                    title = self._clean_title(raw_title)
                    if not bid or len(title) < 6:
                        continue
                    if bid in seen:
                        continue
                    seen.add(bid)
                    candidates.append({
                        "bid": bid,
                        "title": title,
                        "notice_type": self._classify(title, default_type),
                        "publish_date": (row.get("FINISHDAY") or "")[:10],
                        "level_desc": LEVELS.get(str(level), ""),
                        "district": row.get("DISTRICTNAME") or "",
                        "project_no": row.get("PROJECTID") or "",
                    })

        items = []
        for idx, c in enumerate(candidates):
            detail = {}
            if idx < max_details:
                try:
                    resp = self.fetch(BASE + "/ggInfo.html",
                                      params={"bulletin_id": c["bid"]},
                                      timeout=20, verify=False)
                    resp.encoding = "utf-8"
                    detail = self._parse_detail(resp.text)
                except Exception as exc:
                    logger.debug("云南政采正文失败 %s: %s", c["bid"], exc)

            city = self._guess_city(c["title"]) or self._guess_city(c["district"])
            body = detail.get("content") or (
                f"{c['title']}（{c['level_desc']}公告，来源：云南省政府采购网，"
                "正文请点击原文查看）")
            items.append(self.normalize({
                "source_id": f"ynccgp-{c['bid']}",
                "source_name": "云南省政府采购网",
                "title": c["title"],
                "notice_type": c["notice_type"],
                "province": "云南",
                "city": city,
                "industry": "政府采购",
                "publish_date": c["publish_date"],
                "budget": detail.get("budget", ""),
                "buyer": detail.get("buyer", ""),
                "agency": detail.get("agency", ""),
                "content": body,
                "detail_url": BASE + "/ggmxinfo.html?bulletinid=" + c["bid"],
                "is_important": 0,
            }))
        return items
