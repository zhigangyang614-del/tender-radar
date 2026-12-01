# -*- coding: utf-8 -*-
"""代理池：多来源加载、健康检查、失败剔除、选路策略。

设计要点：
- 三种代理源：static（内联列表）、api（HTTP 接口返回文本）、file（本地文件）。
- 三种选路策略：round_robin（轮询）、random（随机）、least_failed（优先低失败次数）。
- 线程安全：定时任务与 Web 服务可能并发访问，全部加锁。
- 默认关闭：必须显式配置代理源才启用，避免无意中对目标站点施加压力。
- 合规：仅用于合规限速和分散请求，请遵守目标站 robots.txt 与服务条款。
"""
import os
import re
import time
import random
import threading
from collections import defaultdict
from datetime import datetime

import requests

from config import PROXY_SETTINGS, HTTP_HEADERS

IP_PORT_RE = re.compile(
    r"(https?://)?(\d{1,3}(?:\.\d{1,3}){3}):(\d{1,5})")


class ProxyNode:
    """一个代理节点及其健康状态。"""

    __slots__ = ("url", "protocol", "fail_count", "success_count",
                 "last_checked", "last_used", "disabled")

    def __init__(self, url, protocol="http"):
        self.url = url.strip()
        self.protocol = protocol
        self.fail_count = 0
        self.success_count = 0
        self.last_checked = 0.0
        self.last_used = 0.0
        self.disabled = False

    def as_requests_dict(self):
        return {"http": self.url, "https": self.url}

    def to_dict(self):
        return {
            "url": self.url,
            "fail_count": self.fail_count,
            "success_count": self.success_count,
            "last_checked": (datetime.fromtimestamp(self.last_checked).strftime("%Y-%m-%d %H:%M:%S")
                             if self.last_checked else ""),
            "disabled": self.disabled,
        }


class ProxyPool:
    """线程安全的代理池。"""

    def __init__(self, settings=None):
        self.settings = settings or PROXY_SETTINGS
        self.enabled = bool(self.settings.get("enabled", False))
        self.strategy = self.settings.get("strategy", "round_robin")
        self.max_fail = self.settings.get("max_fail", 3)
        self.check_interval = self.settings.get("check_interval", 300)
        self.check_timeout = self.settings.get("check_timeout", 8)
        self.check_url = self.settings.get("check_url", "http://httpbin.org/ip")
        self._nodes = []
        self._cursor = 0
        self._cache = {}          # API 源缓存: url -> (timestamp, [ProxyNode])
        self._lock = threading.RLock()
        self._session = requests.Session()
        self._session.headers.update(HTTP_HEADERS)

    # ---------- 加载 ----------
    def _parse_text(self, text):
        nodes = []
        for m in IP_PORT_RE.finditer(text or ""):
            scheme = (m.group(1) or "http://").rstrip("/:")
            ip, port = m.group(2), m.group(3)
            if not (1 <= int(port) <= 65535):
                continue
            nodes.append(ProxyNode(f"{scheme}://{ip}:{port}", scheme))
        return nodes

    def _load_static(self, source):
        return self._parse_text("\n".join(source.get("items", [])))

    def _load_api(self, source):
        url = source["url"]
        ttl = source.get("cache_seconds", self.settings.get("source_cache_seconds", 600))
        cached = self._cache.get(url)
        if cached and (time.time() - cached[0]) < ttl:
            return [ProxyNode(n.url, n.protocol) for n in cached[1]]
        try:
            resp = self._session.get(url, timeout=self.settings.get("source_timeout", 10))
            resp.raise_for_status()
            nodes = self._parse_text(resp.text)
            self._cache[url] = (time.time(), nodes)
            return [ProxyNode(n.url, n.protocol) for n in nodes]
        except Exception as exc:
            print(f"[proxy_pool] API 源加载失败 {url}: {exc}")
            return []

    def _load_file(self, source):
        path = source.get("path", "")
        if not os.path.isabs(path):
            path = os.path.join(os.path.dirname(os.path.abspath(__file__)), path)
        try:
            with open(path, encoding="utf-8") as fh:
                return self._parse_text(fh.read())
        except Exception as exc:
            print(f"[proxy_pool] 文件源加载失败 {path}: {exc}")
            return []

    def reload(self):
        """从所有配置的源重新加载代理列表。"""
        if not self.enabled:
            return 0
        loaders = {"static": self._load_static, "api": self._load_api, "file": self._load_file}
        nodes = []
        seen = set()
        for source in self.settings.get("sources", []):
            loader = loaders.get(source.get("type"))
            if not loader:
                continue
            for node in loader(source):
                if node.url not in seen:
                    seen.add(node.url)
                    nodes.append(node)
        with self._lock:
            self._nodes = nodes
            self._cursor = 0
        return len(nodes)

    # ---------- 选路 ----------
    def _available(self):
        now = time.time()
        return [n for n in self._nodes
                if not n.disabled and n.fail_count < self.max_fail
                and (not n.last_checked or (now - n.last_checked) < self.check_interval)]

    def get(self):
        """按策略返回一个代理节点；无可用代理返回 None。"""
        if not self.enabled:
            return None
        with self._lock:
            if not self._nodes:
                self.reload()
            candidates = [n for n in self._nodes
                          if not n.disabled and n.fail_count < self.max_fail]
            if not candidates:
                return None
            if self.strategy == "random":
                node = random.choice(candidates)
            elif self.strategy == "least_failed":
                node = min(candidates, key=lambda n: (n.fail_count, -n.success_count))
            else:
                node = candidates[self._cursor % len(candidates)]
                self._cursor += 1
            node.last_used = time.time()
            return node

    def get_dict(self):
        node = self.get()
        return node.as_requests_dict() if node else None

    def report_success(self, node):
        if not node:
            return
        with self._lock:
            node.success_count += 1
            node.fail_count = max(0, node.fail_count - 1)

    def report_failure(self, node):
        if not node:
            return
        with self._lock:
            node.fail_count += 1
            node.last_checked = time.time()
            if node.fail_count >= self.max_fail:
                node.disabled = True

    # ---------- 健康检查 ----------
    def health_check(self, force=False):
        """并发检查所有代理可用性，返回 (alive, dead) 数量。"""
        if not self.enabled:
            return 0, 0
        with self._lock:
            nodes = list(self._nodes)
        if not nodes:
            return 0, 0

        alive, dead = 0, 0
        for node in nodes:
            if not force and time.time() - node.last_checked < self.check_interval:
                continue
            try:
                resp = self._session.get(
                    self.check_url, proxies=node.as_requests_dict(),
                    timeout=self.check_timeout)
                ok = resp.status_code == 200
            except Exception:
                ok = False
            with self._lock:
                node.last_checked = time.time()
                if ok:
                    node.fail_count = 0
                    node.disabled = False
                    alive += 1
                else:
                    node.fail_count += 1
                    if node.fail_count >= self.max_fail:
                        node.disabled = True
                    dead += 1
        return alive, dead

    def status(self):
        with self._lock:
            total = len(self._nodes)
            active = sum(1 for n in self._nodes if not n.disabled and n.fail_count < self.max_fail)
            return {
                "enabled": self.enabled,
                "strategy": self.strategy,
                "total": total,
                "active": active,
                "disabled": total - active,
                "nodes": [n.to_dict() for n in self._nodes],
            }


_pool_instance = None
_pool_lock = threading.Lock()


def get_pool():
    """全局单例。"""
    global _pool_instance
    if _pool_instance is None:
        with _pool_lock:
            if _pool_instance is None:
                _pool_instance = ProxyPool()
                if _pool_instance.enabled:
                    _pool_instance.reload()
    return _pool_instance
