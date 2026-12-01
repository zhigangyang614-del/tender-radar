# -*- coding: utf-8 -*-
"""定时任务调度器：周期性采集 + 代理池健康检查 + 增量入库。

两种运行方式：
  1) 独立进程：python scheduler.py（前台常驻）
  2) 内嵌 Web：app.py 中 start_scheduler()（单进程同时提供 Web 与采集）

任务定义来自 config.SCHEDULER_SETTINGS，每条支持：
  - trigger: interval（每 interval_minutes 分钟）或 cron
  - enabled: 是否启用
  - params: 传给采集器的参数（如 count、pages、days）

合规提醒：真实源（ccgp/ggzy）默认关闭，启用前请确认已配置代理池并限速。
"""
import logging
from datetime import datetime

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

import config
from collectors import run_collector
from database import upsert_notices, log_crawl
from proxy_pool import get_pool

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

_scheduler = None


def run_collector_job(name, params=None):
    """执行一次采集并增量入库，写 crawl_log。"""
    params = params or {}
    started = datetime.now()
    try:
        items = run_collector(name, **params)
        new = upsert_notices(items)
        log_crawl(name, "success", len(items), new)
        logger.info("采集完成 [%s]: 获取 %d 条，新增 %d 条（耗时 %s）",
                    name, len(items), new, datetime.now() - started)
        # 有新数据且启用推送时，触发订阅推送
        if new > 0 and config.PUSH_SETTINGS.get("enabled", False):
            from notifier import check_and_push
            result = check_and_push()
            logger.info("订阅推送: %s", result)
        return True
    except Exception as exc:
        log_crawl(name, "failed", 0, 0, str(exc))
        logger.exception("采集失败 [%s]: %s", name, exc)
        return False


def run_health_check():
    """代理池健康检查。"""
    pool = get_pool()
    if not pool.enabled:
        return
    alive, dead = pool.health_check()
    logger.info("代理健康检查: 可用 %d，失效 %d", alive, dead)


def build_scheduler(settings=None):
    """根据配置构建 BackgroundScheduler。"""
    settings = settings or config.SCHEDULER_SETTINGS
    scheduler = BackgroundScheduler(timezone=settings.get("timezone", "Asia/Shanghai"))

    for job in settings.get("jobs", []):
        if not job.get("enabled", False):
            continue
        name = job["collector"]
        trigger_type = job.get("trigger", "interval")
        if trigger_type == "cron":
            trigger = CronTrigger.from_crontab(
                job.get("cron", "0 3 * * *"),
                timezone=settings.get("timezone", "Asia/Shanghai"))
        else:
            trigger = IntervalTrigger(minutes=job.get("interval_minutes", 60))
        # ID 含触发方式，避免同一采集器的 interval + cron 两个任务互相覆盖
        job_id = f"collect_{name}_{job.get('trigger', 'interval')}"
        scheduler.add_job(
            run_collector_job, trigger=trigger,
            args=[name, job.get("params", {})],
            id=job_id, replace_existing=True,
            name=f"采集-{name}-{job.get('trigger', 'interval')}")
        logger.info("已注册任务: %s (%s)", name, trigger)

    pool = get_pool()
    if pool.enabled:
        scheduler.add_job(
            run_health_check, trigger=IntervalTrigger(
                seconds=settings.get("proxy_check_minutes", 10) * 60),
            id="proxy_health", replace_existing=True, name="代理健康检查")
        logger.info("已注册代理健康检查任务")

    return scheduler


def start_scheduler(settings=None):
    """启动全局调度器（幂等）。"""
    global _scheduler
    settings = settings or config.SCHEDULER_SETTINGS
    if not settings.get("enabled", False):
        logger.info("定时任务已禁用")
        return None
    if _scheduler and _scheduler.running:
        return _scheduler

    _scheduler = build_scheduler(settings)
    _scheduler.start()

    if settings.get("run_on_start", False):
        for job in settings.get("jobs", []):
            if job.get("enabled", False):
                run_collector_job(job["collector"], job.get("params", {}))

    logger.info("定时任务调度器已启动，共 %d 个任务",
                len(_scheduler.get_jobs()))
    return _scheduler


def stop_scheduler():
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("定时任务调度器已停止")


def scheduler_status():
    jobs = []
    if _scheduler:
        for job in _scheduler.get_jobs():
            jobs.append({
                "id": job.id,
                "name": job.name,
                "next_run": str(job.next_run_time) if job.next_run_time else None,
                "trigger": str(job.trigger),
            })
    return {
        "enabled": bool(_scheduler and _scheduler.running),
        "jobs": jobs,
    }


if __name__ == "__main__":
    import time
    start_scheduler()
    try:
        while True:
            time.sleep(60)
    except KeyboardInterrupt:
        stop_scheduler()
