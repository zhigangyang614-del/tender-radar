# -*- coding: utf-8 -*-
"""初始化数据库并灌入示例数据。用法：python init_data.py"""
import sys
from datetime import datetime

from database import init_db, upsert_notices, log_crawl, get_stats
from config import COLLECTOR_SETTINGS
from collectors import run_collector


def main():
    print("[1/3] 初始化数据库...")
    init_db()

    print("[2/3] 运行采集器...")
    total_new = 0
    for name, cfg in COLLECTOR_SETTINGS.items():
        if not cfg.get("enabled"):
            print(f"  - {name}: 已禁用（{cfg.get('note', '')}）")
            continue
        try:
            # 采集器参数由配置里的 params 决定；count 兼容旧示例数据器
            params = dict(cfg.get("params", {}))
            if "count" in cfg and "count" not in params:
                params["count"] = cfg["count"]
            if not params:
                params = {"count": 100}
            items = run_collector(name, **params)
            new = upsert_notices(items)
            total_new += new
            log_crawl(name, "success", len(items), new)
            print(f"  - {name}: 采集 {len(items)} 条，新增 {new} 条")
        except Exception as exc:
            log_crawl(name, "failed", 0, 0, str(exc))
            print(f"  - {name}: 失败 - {exc}")

    print("[3/3] 数据统计...")
    stats = get_stats()
    print(f"  总计 {stats['total']} 条，今日 {stats['today_count']} 条")
    print("  分类:", stats["by_type"])
    print("完成。")


if __name__ == "__main__":
    main()
