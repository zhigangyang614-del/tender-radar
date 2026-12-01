# -*- coding: utf-8 -*-
"""招采雷达 - Flask Web 服务。

路由设计与 yfbzb.com 对齐：
  /                          首页
  /search/invitedBidSearch   招标公告列表
  /search/winBidSearch       中标信息列表
  /search/procurementIntention 采购意向
  /search/proposedProject    拟建项目
  /detail/<id>               公告详情
  /api/notices               JSON 接口（供二次开发）
  /api/stats                 统计接口
  /api/collect               手动触发采集
  /subscribe                 订阅管理
"""
import os
import json
from datetime import datetime
from flask import (Flask, render_template, request, jsonify, redirect,
                   url_for, abort, Response)

import config
from database import (init_db, search_notices, get_notice, get_stats,
                      get_latest_by_type, add_subscription, upsert_notices, log_crawl,
                      list_subscriptions, update_subscription, delete_subscription)
from collectors import run_collector
from proxy_pool import get_pool
from scheduler import start_scheduler, scheduler_status
from notifier import check_and_push, send_test

app = Flask(__name__)
app.config["JSON_AS_ASCII"] = False
init_db()

# 空库自动灌种子数据：沙箱部署时 data/ 目录不含本地 .db，需保证开箱有内容
def _ensure_seed_data():
    """公网冷启动（空库）时只跑白名单里的轻量采集，避免启动超时。

    其余数据源由定时任务在启动后逐步补全，也可用 /api/collect 手动触发。
    """
    try:
        from database import get_stats
        if get_stats().get("total", 0) == 0:
            from collectors import run_collector
            from database import upsert_notices
            whitelist = getattr(config, "STARTUP_COLLECTORS", ["ccgp_gov"])
            for name in whitelist:
                cfg = config.COLLECTOR_SETTINGS.get(name, {})
                if not cfg.get("enabled"):
                    continue
                params = dict(cfg.get("params", {}))
                if "count" in cfg and "count" not in params:
                    params["count"] = cfg["count"]
                # 启动灌数要快（沙箱有启动超时），先小批量保证有内容
                if name == "ccgp_gov":
                    params["pages"] = 1
                    params["max_details"] = 12
                    params["categories"] = ["gkzb"]
                items = run_collector(name, **params)
                upsert_notices(items)
    except Exception:
        pass


_ensure_seed_data()

# 内嵌启动定时任务（可通过 config.SCHEDULER_SETTINGS["enabled"] 关闭）
if config.SCHEDULER_SETTINGS.get("enabled", False):
    start_scheduler()

PAGE_SIZE = 20


@app.context_processor
def inject_globals():
    return {
        "site_name": config.SITE_NAME,
        "site_subtitle": config.SITE_SUBTITLE,
        "site_description": config.SITE_DESCRIPTION,
        "notice_types": config.NOTICE_TYPES,
        "provinces": config.PROVINCES,
        "industries": config.INDUSTRIES,
        "now": datetime.now(),
    }


def _paginate_url(page):
    args = request.args.to_dict()
    args["pageNo"] = page
    return url_for(request.endpoint, **args)


def _render_list(template="list.html", fixed_type=""):
    keyword = request.args.get("keyword", "")
    notice_type = fixed_type or request.args.get("noticeType", "")
    province = request.args.get("provinceId", "")
    industry = request.args.get("industry", "")
    invited_bid_type = request.args.get("invitedBidType", "")
    time_type = request.args.get("timeType", "")
    search_mode = request.args.get("searchMode", "title")
    sort = request.args.get("sort", "date")
    try:
        page_no = max(1, int(request.args.get("pageNo", 1)))
    except ValueError:
        page_no = 1

    total, rows = search_notices(
        keyword=keyword, notice_type=notice_type, province=province,
        industry=industry, invited_bid_type=invited_bid_type,
        time_type=time_type, page_no=page_no, page_size=PAGE_SIZE,
        search_mode=search_mode, sort=sort,
    )
    total_pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    return render_template(
        template, notices=rows, total=total, page_no=page_no,
        total_pages=total_pages, paginate_url=_paginate_url,
        keyword=keyword, notice_type=notice_type, province=province,
        industry=industry, invited_bid_type=invited_bid_type,
        time_type=time_type, search_mode=search_mode,
        time_ranges=config.TIME_RANGES,
        invited_bid_types=config.INVITED_BID_TYPES,
        title_suffix=config.NOTICE_TYPES.get(notice_type, "全部招标信息"),
    )


@app.route("/")
def index():
    stats = get_stats()
    latest = get_latest_by_type(6)
    return render_template("index.html", stats=stats, latest=latest)


@app.route("/search/invitedBidSearch")
def invited_bid_search():
    return _render_list(fixed_type=request.args.get("noticeType", ""))


@app.route("/search/winBidSearch")
def win_bid_search():
    return _render_list(fixed_type="2")


@app.route("/search/procurementIntention")
def procurement_intention():
    return _render_list(fixed_type="6")


@app.route("/search/proposedProject")
def proposed_project():
    return _render_list(fixed_type="7")


@app.route("/detail/<path:notice_id>")
def detail(notice_id):
    row = get_notice(notice_id)
    if not row:
        abort(404)
    _, related = search_notices(
        keyword=row["industry"], notice_type=row["notice_type"],
        page_size=6)
    return render_template("detail.html", notice=row, related=related)


@app.route("/subscribe", methods=["GET", "POST"])
def subscribe():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        keywords = request.form.get("keywords", "").strip()
        province = request.form.get("province", "")
        types = request.form.getlist("notice_types")
        contact = request.form.get("contact", "").strip()
        channel = request.form.get("channel", config.PUSH_SETTINGS.get("default_channel", "serverchan"))
        channel_key = request.form.get("channel_key", "").strip()
        if not name:
            return render_template("subscribe.html", error="订阅名称为必填项")
        add_subscription(name, keywords, province, types, contact,
                         channel=channel, channel_key=channel_key)
        return render_template("subscribe.html", success=True)
    return render_template("subscribe.html")


@app.route("/api/notices")
def api_notices():
    keyword = request.args.get("keyword", "")
    notice_type = request.args.get("noticeType", "")
    province = request.args.get("provinceId", "")
    try:
        page_no = max(1, int(request.args.get("pageNo", 1)))
        page_size = min(100, max(1, int(request.args.get("pageSize", 20))))
    except ValueError:
        page_no, page_size = 1, 20
    total, rows = search_notices(
        keyword=keyword, notice_type=notice_type, province=province,
        page_no=page_no, page_size=page_size)
    return jsonify({"total": total, "pageNo": page_no, "pageSize": page_size, "list": rows})


@app.route("/api/stats")
def api_stats():
    return jsonify(get_stats())


@app.route("/api/collect", methods=["POST"])
def api_collect():
    """手动触发采集。默认使用 COLLECTOR_SETTINGS 里的参数，可用 params 覆盖。"""
    payload = request.get_json(silent=True) or {}
    name = payload.get("collector", "seed")
    try:
        cfg = config.COLLECTOR_SETTINGS.get(name, {})
        params = dict(cfg.get("params", {}))
        if "count" in cfg and "count" not in params:
            params["count"] = cfg["count"]
        if not params:
            params = {"count": 100}
        params.update(payload.get("params") or {})
        items = run_collector(name, **params)
        new = upsert_notices(items)
        log_crawl(name, "success", len(items), new)
        return jsonify({"ok": True, "collector": name, "total": len(items), "new": new})
    except Exception as exc:
        log_crawl(name, "failed", 0, 0, str(exc))
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/proxies")
def api_proxies():
    """代理池状态。"""
    return jsonify(get_pool().status())


@app.route("/api/proxies/reload", methods=["POST"])
def api_proxies_reload():
    """重新加载代理源。"""
    pool = get_pool()
    count = pool.reload()
    return jsonify({"ok": True, "loaded": count, "status": pool.status()})


@app.route("/api/proxies/health", methods=["POST"])
def api_proxies_health():
    """触发代理健康检查。"""
    pool = get_pool()
    alive, dead = pool.health_check(force=True)
    return jsonify({"ok": True, "alive": alive, "dead": dead})


@app.route("/api/subscriptions", methods=["GET", "POST"])
def api_subscriptions():
    """订阅列表 / 新建订阅。"""
    if request.method == "GET":
        return jsonify({"total": len(list_subscriptions()), "list": list_subscriptions()})
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"ok": False, "error": "name 必填"}), 400
    add_subscription(
        name, data.get("keywords", ""), data.get("province", ""),
        data.get("notice_types", []), data.get("contact", ""),
        channel=data.get("channel", config.PUSH_SETTINGS.get("default_channel", "serverchan")),
        channel_key=data.get("channel_key", ""),
        enabled=int(data.get("enabled", 1)))
    return jsonify({"ok": True, "name": name})


@app.route("/api/subscriptions/<int:sub_id>", methods=["PUT", "DELETE"])
def api_subscription_item(sub_id):
    """更新 / 删除订阅。"""
    if request.method == "DELETE":
        delete_subscription(sub_id)
        return jsonify({"ok": True})
    data = request.get_json(silent=True) or {}
    if "enabled" in data:
        data["enabled"] = int(bool(data["enabled"]))
    if "notice_types" in data:
        data["notice_types"] = json.dumps(data["notice_types"], ensure_ascii=False)
    update_subscription(sub_id, **data)
    return jsonify({"ok": True})


@app.route("/api/subscriptions/<int:sub_id>/test", methods=["POST"])
def api_subscription_test(sub_id):
    """发送测试推送，验证通道配置。"""
    sub = next((s for s in list_subscriptions() if s["id"] == sub_id), None)
    if not sub:
        return jsonify({"ok": False, "error": "订阅不存在"}), 404
    ok, msg = send_test(sub.get("channel", "serverchan"), sub.get("channel_key", ""),
                        title=f"【{config.SITE_NAME}】通道测试",
                        content=f"订阅「{sub['name']}」推送通道测试成功。")
    return jsonify({"ok": ok, "message": msg})


@app.route("/api/push/run", methods=["POST"])
def api_push_run():
    """手动触发一次订阅推送检查。"""
    return jsonify({"ok": True, "result": check_and_push()})


@app.route("/api/scheduler")
def api_scheduler():
    """定时任务状态。"""
    return jsonify(scheduler_status())


@app.errorhandler(404)
def not_found(e):
    return render_template("404.html"), 404


if __name__ == "__main__":
    # 云平台通过 PORT 注入端口，必须绑定 0.0.0.0；本地默认 5000
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
