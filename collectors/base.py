# -*- coding: utf-8 -*-
"""采集器基类：统一接口、HTTP 请求、代理池、限速、重试、日志。"""
import time
import random
import logging
from abc import ABC, abstractmethod

import requests

from config import HTTP_HEADERS
from proxy_pool import get_pool

logger = logging.getLogger(__name__)


class BaseCollector(ABC):
    name = "base"
    description = "基础采集器"

    def __init__(self, delay=1.0, use_proxy=None, retries=3):
        self.delay = delay
        self.retries = retries
        self.pool = get_pool()
        self.use_proxy = self.pool.enabled if use_proxy is None else use_proxy
        self.session = requests.Session()
        self.session.headers.update(HTTP_HEADERS)
        self.last_proxy = None

    def _throttle(self):
        """基础限速 + 随机抖动，避免固定节奏被识别。"""
        time.sleep(self.delay + random.uniform(0, 0.4))

    def _proxies(self):
        node = self.pool.get() if self.use_proxy else None
        self.last_proxy = node
        return node.as_requests_dict() if node else None

    def fetch(self, url, method="get", retries=None, **kwargs):
        """带限速、代理轮换与指数退避的请求。

        - 每次请求从代理池取一个代理；失败则报告并换下一个重试。
        - 重试退避：1s、2s、4s ... 加随机抖动。
        - 代理池关闭或未配置代理时，退化为直连并仍限速重试。
        """
        retries = self.retries if retries is None else retries
        kwargs.setdefault("timeout", 20)
        last_exc = None

        for attempt in range(retries + 1):
            self._throttle()
            node = self.pool.get() if self.use_proxy else None
            self.last_proxy = node
            proxies = node.as_requests_dict() if node else None
            if proxies:
                kwargs["proxies"] = proxies
            else:
                kwargs.pop("proxies", None)

            try:
                if method.lower() == "post":
                    resp = self.session.post(url, **kwargs)
                else:
                    resp = self.session.get(url, **kwargs)
                resp.raise_for_status()
                if node:
                    self.pool.report_success(node)
                return resp
            except Exception as exc:
                last_exc = exc
                if node:
                    self.pool.report_failure(node)
                logger.debug("[%s] 请求失败 %s (第 %d 次): %s",
                             self.name, url, attempt + 1, exc)
                if attempt < retries:
                    backoff = (2 ** attempt) + random.uniform(0, 0.5)
                    time.sleep(backoff)

        raise last_exc

    def fetch_json(self, url, **kwargs):
        resp = self.fetch(url, **kwargs)
        return resp.json()

    @abstractmethod
    def collect(self, **kwargs):
        """返回标准化公告字典列表。"""
        raise NotImplementedError

    @staticmethod
    def normalize(item):
        """补齐字段、清洗空白。"""
        defaults = {
            "source_id": "", "source_name": "", "title": "", "notice_type": "招标公告",
            "province": "", "city": "", "industry": "", "publish_date": "", "budget": "",
            "buyer": "", "agency": "", "content": "", "detail_url": "", "is_important": 0,
        }
        defaults.update({k: v for k, v in item.items() if v is not None})
        if isinstance(defaults["title"], str):
            defaults["title"] = " ".join(defaults["title"].split())
        if isinstance(defaults["content"], str):
            defaults["content"] = defaults["content"].strip()
        return defaults
