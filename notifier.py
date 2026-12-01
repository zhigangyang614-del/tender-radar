# -*- coding: utf-8 -*-
"""订阅推送：微信通道（Server酱 / PushPlus / 企业微信机器人）+ 规则匹配 + 增量去重。

流程：
  采集入库 → check_and_push() → 对每条启用订阅，找出匹配的新公告
           → 过滤已推送过的（push_log）→ 按通道推送 → 记录结果

避免骚扰：
- 每个订阅每天最多推送 N 条（配置 max_per_run），超出留到下次；
- 同一公告对同一订阅只推一次（push_log 唯一约束）；
- 推送失败不标记为已推送，下次会重试。

通道接入：
- serverchan: SendKey(SCT开头)，POST https://sctapi.ftqq.com/{key}.send  title/desp，成功 code==0
- pushplus:   token，POST https://www.pushplus.plus/send  JSON，成功 code==200
- wecom_bot:  企业微信群机器人 Webhook key，POST https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key={key}
- console:    仅打印日志，用于无密钥时本地验证链路（测试用）
"""
import json
import os
import logging
from datetime import datetime

import requests

import config
from database import (list_subscriptions, get_push_log, record_push,
                      search_notices, count_today_pushes)

logger = logging.getLogger(__name__)


def _env_key(name):
    """读取密钥：先进程环境变量，Windows 下再从注册表用户环境变量兜底。

    这样通过 setx / 系统属性写入的持久变量，在当前尚未刷新的会话里也能生效，
    无需重启应用。密钥始终不落库、不写死在代码里。
    """
    val = os.getenv(name, "")
    if val:
        return val
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                val, _ = winreg.QueryValueEx(k, name)
                return val or ""
        except (OSError, FileNotFoundError):
            pass
    return ""


def _match_notice(notice, sub):
    """判断公告是否命中订阅规则（关键词/地区/类型），全部条件为 AND。"""
    keywords = (sub.get("keywords") or "").strip()
    if keywords:
        terms = [t for t in keywords.replace(",", " ").split() if t]
        text = f"{notice.get('title','')} {notice.get('content','')}"
        if not any(t in text for t in terms):
            return False

    province = (sub.get("province") or "").strip()
    if province and province != "全国":
        if province not in (notice.get("province") or ""):
            return False

    try:
        types = json.loads(sub.get("notice_types") or "[]")
    except (ValueError, TypeError):
        types = []
    if types:
        # notice_types 存的是分类代码，转成名称比对
        names = [config.NOTICE_TYPES.get(str(c), "") for c in types]
        if notice.get("notice_type") not in names:
            return False
    return True


def _detail_link(notice):
    """生成可点击的详情链接：公网地址 + 相对路径。未配公网地址则返回空。"""
    url = (notice.get("detail_url") or "").strip()
    if not url:
        return ""
    base = (config.PUSH_SETTINGS.get("public_base_url") or "").rstrip("/")
    if not base:
        return ""
    if url.startswith("http://") or url.startswith("https://"):
        return url  # 采集器给的是完整外链（如官方公告）
    return base + (url if url.startswith("/") else "/" + url)


def _fmt_notice(notice, with_content=True):
    """格式化单条公告：标题可点击 + 元信息 + 正文摘要。

    正文直接嵌入推送，用户点开微信消息即可看具体内容，无需公网；
    如配置了 public_base_url，标题变成可点击链接，点开跳网站详情页。
    """
    link = _detail_link(notice)
    title = f"[{notice['title']}]({link})" if link else notice["title"]
    parts = [
        f"### {title}",
        f"地区：{notice.get('province') or '-'}"
        f"{('·' + notice['city']) if notice.get('city') else ''}｜"
        f"类型：{notice.get('notice_type') or '-'}｜"
        f"预算：{notice.get('budget') or '-'}",
        f"采购人：{notice.get('buyer') or '-'}｜发布：{notice.get('publish_date') or '-'}",
    ]
    if with_content:
        content = (notice.get("content") or "").strip()
        if content:
            # Server酱单条 desp 有长度限制，正文截取前 400 字
            excerpt = content[:400] + ("……" if len(content) > 400 else "")
            parts.append("\n" + excerpt)
        if link:
            parts.append(f"\n[查看完整招标信息 →]({link})")
    return "\n".join(parts) + "\n\n---\n"


# ---------- 微信通道 ----------
def _send_serverchan(key, title, content):
    url = f"https://sctapi.ftqq.com/{key}.send"
    resp = requests.post(url, data={"title": title, "desp": content}, timeout=15)
    data = resp.json()
    return str(data.get("code")) == "0", data.get("message") or str(data)


def _send_pushplus(key, title, content):
    resp = requests.post(
        "https://www.pushplus.plus/send",
        json={"token": key, "title": title, "content": content, "template": "md"},
        timeout=15)
    data = resp.json()
    return data.get("code") == 200, data.get("msg") or str(data)


def _send_wecom_bot(key, title, content):
    url = f"https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key={key}"
    # 企业微信 markdown 消息有 4096 字节限制，简单截断
    text = f"**{title}**\n\n{content}"[:3800]
    resp = requests.post(url, json={"msgtype": "markdown", "markdown": {"content": text}}, timeout=15)
    data = resp.json()
    return data.get("errcode") == 0, data.get("errmsg") or str(data)


def _send_console(key, title, content):
    logger.info("[推送-控制台] %s\n%s", title, content)
    return True, "console"


SENDERS = {
    "serverchan": _send_serverchan,
    "pushplus": _send_pushplus,
    "wecom_bot": _send_wecom_bot,
    "console": _send_console,
}


def send_message(channel, key, title, content):
    """统一发送入口。返回 (ok, message)。"""
    sender = SENDERS.get(channel)
    if not sender:
        return False, f"未知通道: {channel}"
    # 数据库未填密钥时，从环境变量兜底，避免明文落库
    if not key:
        key = {"serverchan": _env_key("SERVERCHAN_KEY"),
               "pushplus": _env_key("PUSHPLUS_TOKEN"),
               "wecom_bot": _env_key("WECOM_BOT_KEY")}.get(channel, "")
    if not key and channel != "console":
        return False, f"通道 {channel} 未配置密钥（数据库或环境变量）"
    try:
        return sender(key, title, content)
    except Exception as exc:
        logger.exception("推送失败 channel=%s: %s", channel, exc)
        return False, str(exc)


def check_and_push(max_per_run=None):
    """扫描所有启用订阅，推送匹配的新公告。

    返回统计: {"subs": n, "matched": n, "pushed": n, "failed": n}
    """
    cfg = config.PUSH_SETTINGS
    max_per_run = max_per_run if max_per_run is not None else cfg.get("max_per_run", 5)
    stats = {"subs": 0, "matched": 0, "pushed": 0, "failed": 0}

    for sub in list_subscriptions(enabled_only=True):
        stats["subs"] += 1
        # 取近期公告（默认近 7 天），按时间倒序
        total, rows = search_notices(
            keyword="",
            notice_type="",
            time_type=str(cfg.get("lookback_days", 7)) if str(cfg.get("lookback_days", 7)) in config.TIME_RANGES else "3",
            page_size=cfg.get("scan_limit", 100))
        matched = [n for n in rows if _match_notice(n, sub)]
        stats["matched"] += len(matched)

        # 当日额度：max_per_run 作为每订阅每日上限，多次调用时扣减剩余额度，
        # 避免定时任务高频触发时超出 Server酱免费额度（5 条/天）。
        today_used = count_today_pushes(sub["id"])
        remaining = max(0, int(max_per_run) - today_used)
        if remaining <= 0:
            logger.info("订阅[%s] 今日已达推送上限 %d 条，跳过", sub["name"], today_used)
            continue

        pending = []
        for n in matched:
            if get_push_log(sub["id"], n["id"]):
                continue
            pending.append(n)
            if len(pending) >= remaining:
                break

        if not pending:
            continue

        content = "\n".join(_fmt_notice(n) for n in pending)
        title = f"【{config.SITE_NAME}】{sub['name']}：{len(pending)} 条新标讯"
        ok, msg = send_message(sub.get("channel", "serverchan"),
                               sub.get("channel_key", ""), title, content)
        for n in pending:
            record_push(sub["id"], n["id"], "success" if ok else "failed", msg)
        if ok:
            stats["pushed"] += len(pending)
            logger.info("订阅[%s] 推送成功 %d 条", sub["name"], len(pending))
        else:
            stats["failed"] += len(pending)
            logger.warning("订阅[%s] 推送失败: %s", sub["name"], msg)
    return stats


def send_test(channel, key, title="测试消息", content="这是一条来自招采雷达的测试推送。"):
    """发送测试消息，用于验证通道配置。"""
    return send_message(channel, key, title, content)
