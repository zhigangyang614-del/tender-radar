# -*- coding: utf-8 -*-
"""采集器注册表与统一调度。"""
from .base import BaseCollector
from .seed import SeedCollector
from .ccgp import CCGPCollector
from .ggzy import GGZYCollector
from .ccgp_gov import CCGPGovCollector

REGISTRY = {
    "seed": SeedCollector,
    "ccgp": CCGPCollector,
    "ggzy": GGZYCollector,
    "ccgp_gov": CCGPGovCollector,
}


def run_collector(name, **kwargs):
    cls = REGISTRY.get(name)
    if not cls:
        raise ValueError(f"未知采集器: {name}")
    collector = cls()
    return collector.collect(**kwargs)
