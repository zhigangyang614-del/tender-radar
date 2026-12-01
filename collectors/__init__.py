# -*- coding: utf-8 -*-
"""采集器注册表与统一调度。"""
from .base import BaseCollector
from .seed import SeedCollector
from .ccgp import CCGPCollector
from .ggzy import GGZYCollector
from .ccgp_gov import CCGPGovCollector
from .ccgp_yunnan import CCGPYunnanCollector
from .ggzy_yn import GGZYYNCollector, GGZYYNKMCollector
from .cebpub import CEBPubCollector
from .chinalco import ChinalcoCollector
from .yn_airport import YNAirportCollector

REGISTRY = {
    "seed": SeedCollector,
    "ccgp": CCGPCollector,
    "ggzy": GGZYCollector,
    "ccgp_gov": CCGPGovCollector,
    # 2026-12-02 新增：用户提供的 6 个招标网址（按入口分别注册）
    "ccgp_yunnan": CCGPYunnanCollector,
    "ggzy_yn": GGZYYNCollector,
    "ggzy_yn_km": GGZYYNKMCollector,
    "cebpub": CEBPubCollector,
    "chinalco": ChinalcoCollector,
    "yn_airport": YNAirportCollector,
}


def run_collector(name, **kwargs):
    cls = REGISTRY.get(name)
    if not cls:
        raise ValueError(f"未知采集器: {name}")
    collector = cls()
    return collector.collect(**kwargs)
