# -*- coding: utf-8 -*-
"""云南省公共资源交易信息网采集器（ggzy.yn.gov.cn）。

对应两个用户入口（同一平台的不同前端入口，分别注册为独立数据源）：
  https://ggzy.yn.gov.cn/homePage#/tradeHall/tradeList            -> ggzy_yn
  https://ggzy.yn.gov.cn/ynggfwpt-home-web/#/homePage?page=km     -> ggzy_yn_km

抓取策略：站点是 Vue SPA，但前端调用的官方 JSON 接口可直接访问，无需登录、无验证码：
  Base: https://ggzy.yn.gov.cn/ynggfwpt-home-api
  POST /jyInfo/zfcg/getCgggList              政府采购-采购公告
  POST /jyInfo/zfcg/getZbjgList              政府采购-中标(成交)结果
  POST /jyzyCenter/jyInfo/gcjs/getZbggList   工程建设-招标公告
  POST /jyzyCenter/jyInfo/gcjs/getZbJgGgList 工程建设-中标结果公告
  GET  /jyInfo/zfcg/findCgggByGuid?guid=...          公告正文
  GET  /jyInfo/zfcg/findZbjgByGuid?guid=...          成交公告正文
  GET  /jyzyCenter/jyInfo/gcjs/findZbggByGuid?guid=...   工程公告正文
  GET  /jyzyCenter/jyInfo/gcjs/findZbJgGgByGuid?guid=... 工程结果正文

昆明分站（page=km）通过 region_keywords 过滤昆明本地项目，并扩大翻页范围，
与省本级源互补；同一 guid 由 hash 去重，不会重复入库。
"""
import re
import logging
from datetime import datetime

from bs4 import BeautifulSoup

from .base import BaseCollector

logger = logging.getLogger(__name__)

API = "https://ggzy.yn.gov.cn/ynggfwpt-home-api"
PORTAL = "https://ggzy.yn.gov.cn/homePage#/tradeHall/tradeDetail?guid="

# key, 列表接口, 公告类型, 栏目名, 详情接口, 标题字段, 日期字段
ENDPOINTS = [
    ("zfcg_cggg", "/jyInfo/zfcg/getCgggList", "招标公告", "政府采购·采购公告",
     "/jyInfo/zfcg/findCgggByGuid", "bulletintitle", "bulletinstarttime"),
    ("zfcg_zbjg", "/jyInfo/zfcg/getZbjgList", "中标信息", "政府采购·中标结果",
     "/jyInfo/zfcg/findZbjgByGuid", "winbidbulletintitle", "winbidbulletinstarttime"),
    ("gcjs_zbgg", "/jyzyCenter/jyInfo/gcjs/getZbggList", "招标公告", "工程建设·招标公告",
     "/jyzyCenter/jyInfo/gcjs/findZbggByGuid", "bulletinname", "bulletinissuetime"),
    ("gcjs_zbjg", "/jyzyCenter/jyInfo/gcjs/getZbJgGgList", "中标信息", "工程建设·中标结果",
     "/jyzyCenter/jyInfo/gcjs/findZbJgGgByGuid", "bulletinname", "bulletinissuetime"),
]

KM_KEYWORDS = [
    "昆明", "五华", "盘龙", "官渡", "西山", "呈贡", "晋宁", "安宁", "富民",
    "宜良", "嵩明", "石林", "禄劝", "寻甸", "东川", "滇中新区",
]

YN_CITIES = [
    "昆明", "曲靖", "玉溪", "保山", "昭通", "丽江", "普洱", "临沧", "楚雄",
    "红河", "文山", "西双版纳", "大理", "德宏", "怒江", "迪庆", "弥勒",
    "个旧", "开远", "蒙自", "盈江", "沧源", "勐腊", "瑞丽", "腾冲",
]


class GGZYYNCollector(BaseCollector):
    name = "ggzy_yn"
    description = "云南省公共资源交易信息网（交易大厅）"

    def __init__(self, delay=0.35, use_proxy=False, retries=2, **kwargs):
        super().__init__(delay=delay, use_proxy=use_proxy, retries=retries)

    @staticmethod
    def _clean_date(value):
        s = str(value or "").strip()
        m = re.search(r"(20\d{2})[-/年](\d{1,2})[-/月](\d{1,2})", s)
        if m:
            return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
        return ""

    @staticmethod
    def _guess_city(text):
        for c in YN_CITIES:
            if c in text:
                return c
        return ""

    @staticmethod
    def _strip_html(raw):
        if not raw:
            return ""
        soup = BeautifulSoup(raw, "html.parser")
        return re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()

    def _list_rows(self, ep, page, page_size, area_code):
        resp = self.fetch(API + ep, method="post",
                          json={"areaCode": area_code, "pageNum": page,
                                "pageSize": page_size},
                          timeout=25, verify=False)
        j = resp.json()
        value = j.get("value") or {}
        return value.get("list") or []

    def _detail(self, ep, guid):
        try:
            resp = self.fetch(API + ep, params={"guid": guid},
                              timeout=25, verify=False)
            j = resp.json()
            v = j.get("value") or {}
        except Exception as exc:
            logger.debug("云南公共资源详情失败 %s: %s", guid, exc)
            return {}
        raw = ""
        for key in ("bulletincontent", "winbidbulletincontent", "noticecontent"):
            if v.get(key):
                raw = v[key]
                break
        text = self._strip_html(raw)
        fields = {}
        for label in ("采购人", "采购单位", "招标人", "招标代理", "代理机构",
                      "中标人", "中标金额", "预算金额", "项目编号", "标段编号"):
            m = re.search(re.escape(label) + r"\s*[:：]?\s*([^\s]{1,60})", text)
            if m:
                fields[label] = m.group(1).strip()
        return {
            "content": text[:2000],
            "buyer": fields.get("采购人") or fields.get("采购单位") or fields.get("招标人") or "",
            "agency": fields.get("招标代理") or fields.get("代理机构") or "",
            "budget": fields.get("预算金额") or fields.get("中标金额") or "",
        }

    def collect(self, pages=2, page_size=20, area_code="001",
                max_details=24, region_keywords=None, source_label=None,
                **kwargs):
        """采集云南省公共资源交易信息网公告。

        pages: 每个栏目翻页数
        page_size: 每页条数
        area_code: 区域代码（001 省本级 / 002 昆明，接口当前返回全省数据）
        max_details: 最多抓取多少条正文
        region_keywords: 仅保留标题/交易平台含这些关键词的公告（昆明分站用）
        source_label: 来源显示名
        """
        label = source_label or self.description
        keywords = region_keywords or []
        candidates = []
        seen = set()

        for key, ep, ntype, column, detail_ep, title_key, date_key in ENDPOINTS:
            for page in range(1, int(pages) + 1):
                try:
                    rows = self._list_rows(ep, page, page_size, area_code)
                except Exception as exc:
                    logger.warning("云南公共资源列表失败 %s p%s: %s", key, page, exc)
                    continue
                for row in rows:
                    guid = str(row.get("guid") or "").strip()
                    title = re.sub(r"\s+", " ", str(row.get(title_key) or "")).strip()
                    if not guid or len(title) < 6:
                        continue
                    if keywords:
                        hay = title + " " + str(row.get("jyptid") or "")
                        if not any(k in hay for k in keywords):
                            continue
                    if guid in seen:
                        continue
                    seen.add(guid)
                    pub = self._clean_date(row.get(date_key))
                    if not pub:
                        pub = self._clean_date(row.get("data20260327ReleaseTime"))
                    candidates.append({
                        "guid": guid, "title": title, "notice_type": ntype,
                        "publish_date": pub or datetime.now().strftime("%Y-%m-%d"),
                        "column": column,
                        "detail_ep": detail_ep,
                        "project_no": str(row.get("purchaseprojectcode")
                                          or row.get("tenderprojectcode") or ""),
                        "jyptid": str(row.get("jyptid") or ""),
                    })

        items = []
        for idx, c in enumerate(candidates):
            detail = {}
            if idx < max_details:
                detail = self._detail(c["detail_ep"], c["guid"])
            city = self._guess_city(c["title"]) or self._guess_city(c["jyptid"])
            body = detail.get("content") or (
                f"{c['title']}。栏目：{c['column']}；项目编号：{c['project_no']}；"
                "来源：云南省公共资源交易信息网，正文请点击原文查看。")
            items.append(self.normalize({
                "source_id": f"ggzy-{c['guid']}",
                "source_name": label,
                "title": c["title"],
                "notice_type": c["notice_type"],
                "province": "云南",
                "city": city,
                "industry": "公共资源交易",
                "publish_date": c["publish_date"],
                "budget": detail.get("budget", ""),
                "buyer": detail.get("buyer", ""),
                "agency": detail.get("agency", ""),
                "content": body,
                "detail_url": PORTAL + c["guid"],
                "is_important": 0,
            }))
        return items


class GGZYYNKMCollector(GGZYYNCollector):
    """昆明分站：同一接口，按昆明地域关键词过滤。"""

    name = "ggzy_yn_km"
    description = "云南省公共资源交易信息网·昆明"

    def collect(self, **kwargs):
        kwargs.setdefault("area_code", "002")
        kwargs.setdefault("pages", 4)
        kwargs.setdefault("source_label", self.description)
        kwargs.setdefault("region_keywords", KM_KEYWORDS)
        return super().collect(**kwargs)
