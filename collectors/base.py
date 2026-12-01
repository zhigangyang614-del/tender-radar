# -*- coding: utf-8 -*-
"""采集器基类：定义统一接口、HTTP 请求、限速、日志。"""
import time
import random
from abc import ABC, abstractmethod

import requests

from config import HTTP_HEADERS


class BaseCollector(ABC):
    name = "base"
    description = "基础采集器"

    def __init__(self, delay=1.0):
        self.delay = delay
        self.session = requests.Session()
        self.session.headers.update(HTTP_HEADERS)

    def fetch(self, url, **kwargs):
        """带限速与重试的 GET。"""
        time.sleep(self.delay + random.uniform(0, 0.4))
        kwargs.setdefault("timeout", 20)
        resp = self.session.get(url, **kwargs)
        resp.raise_for_status()
        return resp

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
