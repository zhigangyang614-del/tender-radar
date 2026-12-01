# -*- coding: utf-8 -*-
"""SQLite 数据层：建表、写入去重、检索、统计。"""
import sqlite3
import hashlib
import json
from datetime import datetime, timedelta
from contextlib import contextmanager

from config import DB_PATH, DATA_DIR, NOTICE_TYPES, TIME_RANGES

import os
os.makedirs(DATA_DIR, exist_ok=True)


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with get_conn() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS notices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_id TEXT NOT NULL,
            source_name TEXT NOT NULL,
            title TEXT NOT NULL,
            notice_type TEXT NOT NULL,
            province TEXT,
            city TEXT,
            industry TEXT,
            publish_date TEXT NOT NULL,
            budget TEXT,
            buyer TEXT,
            agency TEXT,
            content TEXT,
            detail_url TEXT,
            hash TEXT UNIQUE,
            is_important INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_notices_type ON notices(notice_type);
        CREATE INDEX IF NOT EXISTS idx_notices_date ON notices(publish_date);
        CREATE INDEX IF NOT EXISTS idx_notices_province ON notices(province);
        CREATE INDEX IF NOT EXISTS idx_notices_hash ON notices(hash);

        CREATE TABLE IF NOT EXISTS subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            keywords TEXT,
            province TEXT,
            notice_types TEXT,
            contact TEXT,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS crawl_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            collector TEXT NOT NULL,
            status TEXT NOT NULL,
            total INTEGER DEFAULT 0,
            new INTEGER DEFAULT 0,
            message TEXT,
            created_at TEXT NOT NULL
        );
        """)
    migrate_subscription_tables()


def make_hash(source_id, title, publish_date):
    raw = f"{source_id}|{title}|{publish_date}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def upsert_notices(items):
    """批量写入，按 hash 去重。返回新增条数。"""
    new_count = 0
    with get_conn() as conn:
        for item in items:
            h = item.get("hash") or make_hash(
                item.get("source_id", ""), item.get("title", ""), item.get("publish_date", ""))
            exists = conn.execute("SELECT 1 FROM notices WHERE hash=?", (h,)).fetchone()
            if not exists:
                # 跨源软去重：同一公告常在多个平台同步发布（如云南政采与
                # 云南公共资源交易网），标题+发布日期一致时只保留首次入库的一条，
                # 避免聚合结果出现重复条目。
                title = item.get("title", "")
                pub = item.get("publish_date", "")
                if title and pub:
                    exists = conn.execute(
                        "SELECT 1 FROM notices WHERE title=? AND publish_date=? LIMIT 1",
                        (title, pub)).fetchone()
            if exists:
                continue
            conn.execute("""
                INSERT INTO notices
                (source_id, source_name, title, notice_type, province, city, industry,
                 publish_date, budget, buyer, agency, content, detail_url, hash, is_important, created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                item.get("source_id", ""), item.get("source_name", "未知来源"),
                item.get("title", ""), item.get("notice_type", "招标公告"),
                item.get("province", ""), item.get("city", ""), item.get("industry", ""),
                item.get("publish_date", ""), item.get("budget", ""), item.get("buyer", ""),
                item.get("agency", ""), item.get("content", ""), item.get("detail_url", ""),
                h, int(item.get("is_important", 0)),
                item.get("created_at") or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ))
            new_count += 1
    return new_count


def log_crawl(collector, status, total=0, new=0, message=""):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO crawl_log (collector,status,total,new,message,created_at) VALUES (?,?,?,?,?,?)",
            (collector, status, total, new, message, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))


def search_notices(keyword="", notice_type="", province="", industry="", invited_bid_type="",
                   time_type="", page_no=1, page_size=20, search_mode="title", sort="date"):
    where = ["1=1"]
    params = []

    if keyword:
        kw = f"%{keyword}%"
        if search_mode == "full":
            where.append("(title LIKE ? OR content LIKE ? OR buyer LIKE ?)")
            params += [kw, kw, kw]
        else:
            where.append("title LIKE ?")
            params.append(kw)

    if notice_type and notice_type in NOTICE_TYPES:
        where.append("notice_type=?")
        params.append(NOTICE_TYPES[notice_type])

    if province and province != "全国":
        where.append("province LIKE ?")
        params.append(f"%{province}%")

    if industry:
        where.append("industry LIKE ?")
        params.append(f"%{industry}%")

    if invited_bid_type == "1":
        where.append("notice_type IN ('招标公告','招标预告')")
    elif invited_bid_type == "2":
        where.append("notice_type IN ('中标信息','候选人公示')")
    elif invited_bid_type == "4":
        where.append("notice_type='拟建项目'")

    if time_type in TIME_RANGES:
        cutoff = (datetime.now() - timedelta(days=TIME_RANGES[time_type])).strftime("%Y-%m-%d")
        where.append("publish_date >= ?")
        params.append(cutoff)

    wsql = " AND ".join(where)
    order = "publish_date DESC, id DESC" if sort == "date" else "is_important DESC, publish_date DESC"

    with get_conn() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM notices WHERE {wsql}", params).fetchone()[0]
        offset = (page_no - 1) * page_size
        rows = conn.execute(
            f"SELECT * FROM notices WHERE {wsql} ORDER BY {order} LIMIT ? OFFSET ?",
            params + [page_size, offset]).fetchall()
    return total, [dict(r) for r in rows]


def get_notice(notice_id):
    """兼容数字 ID 与 '/detail/日期_随机号' 形式的历史 detail_url。"""
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM notices WHERE id=?", (notice_id,)).fetchone()
        if not row:
            # 历史种子数据的 detail_url 形如 /detail/20261201_953632，
            # 末尾随机号对应 source_id 的种子后缀；按 detail_url / source_id 兜底反查。
            key = str(notice_id).split("/")[-1]
            row = conn.execute(
                "SELECT * FROM notices WHERE detail_url LIKE ? OR source_id LIKE ? LIMIT 1",
                (f"%/{key}", f"%{key}")).fetchone()
    return dict(row) if row else None


def get_stats():
    with get_conn() as conn:
        total = conn.execute("SELECT COUNT(*) FROM notices").fetchone()[0]
        today = datetime.now().strftime("%Y-%m-%d")
        today_count = conn.execute("SELECT COUNT(*) FROM notices WHERE publish_date=?", (today,)).fetchone()[0]
        by_type = {}
        for r in conn.execute("SELECT notice_type, COUNT(*) c FROM notices GROUP BY notice_type"):
            by_type[r["notice_type"]] = r["c"]
        by_province = {}
        for r in conn.execute("SELECT province, COUNT(*) c FROM notices GROUP BY province ORDER BY c DESC LIMIT 10"):
            by_province[r["province"]] = r["c"]
        by_industry = {}
        for r in conn.execute("SELECT industry, COUNT(*) c FROM notices GROUP BY industry ORDER BY c DESC LIMIT 10"):
            by_industry[r["industry"]] = r["c"]
        trend = [dict(r) for r in conn.execute(
            "SELECT publish_date, COUNT(*) c FROM notices GROUP BY publish_date ORDER BY publish_date DESC LIMIT 14")]
        trend.reverse()
        sources = [dict(r) for r in conn.execute(
            "SELECT source_name, COUNT(*) c FROM notices GROUP BY source_name ORDER BY c DESC")]
        last_crawl = conn.execute("SELECT created_at FROM crawl_log ORDER BY id DESC LIMIT 1").fetchone()
    return {
        "total": total, "today_count": today_count, "by_type": by_type,
        "by_province": by_province, "by_industry": by_industry,
        "trend": trend, "sources": sources,
        "last_crawl": last_crawl["created_at"] if last_crawl else "",
    }


def get_latest_by_type(limit=6):
    result = {}
    for name in ["招标公告", "中标信息", "采购意向", "拟建项目"]:
        with get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM notices WHERE notice_type=? ORDER BY publish_date DESC, id DESC LIMIT ?",
                (name, limit)).fetchall()
        result[name] = [dict(r) for r in rows]
    return result


def migrate_subscription_tables():
    """兼容旧库：为 subscriptions 增加推送字段，并建立推送记录表。"""
    with get_conn() as conn:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(subscriptions)").fetchall()}
        for col, decl in [("enabled", "INTEGER DEFAULT 1"),
                          ("channel", "TEXT DEFAULT 'serverchan'"),
                          ("channel_key", "TEXT DEFAULT ''")]:
            if col not in cols:
                conn.execute(f"ALTER TABLE subscriptions ADD COLUMN {col} {decl}")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS push_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                subscription_id INTEGER NOT NULL,
                notice_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                message TEXT,
                created_at TEXT NOT NULL,
                UNIQUE(subscription_id, notice_id)
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_push_log_sub ON push_log(subscription_id)")


def add_subscription(name, keywords, province, notice_types, contact,
                     channel="serverchan", channel_key="", enabled=1):
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO subscriptions
               (name,keywords,province,notice_types,contact,channel,channel_key,enabled,created_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (name, keywords, province, json.dumps(notice_types, ensure_ascii=False), contact,
             channel, channel_key, enabled, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))


def list_subscriptions(enabled_only=False):
    with get_conn() as conn:
        if enabled_only:
            rows = conn.execute("SELECT * FROM subscriptions WHERE enabled=1").fetchall()
        else:
            rows = conn.execute("SELECT * FROM subscriptions ORDER BY id DESC").fetchall()
    return [dict(r) for r in rows]


def update_subscription(sub_id, **fields):
    allowed = {"name", "keywords", "province", "notice_types", "contact",
               "channel", "channel_key", "enabled"}
    sets = [f"{k}=?" for k, v in fields.items() if k in allowed]
    if not sets:
        return
    params = [fields[k] for k, _ in fields.items() if k in allowed] + [sub_id]
    with get_conn() as conn:
        conn.execute(f"UPDATE subscriptions SET {','.join(sets)} WHERE id=?", params)


def delete_subscription(sub_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM subscriptions WHERE id=?", (sub_id,))
        conn.execute("DELETE FROM push_log WHERE subscription_id=?", (sub_id,))


def get_push_log(sub_id, notice_id):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM push_log WHERE subscription_id=? AND notice_id=?",
            (sub_id, notice_id)).fetchone()
    return dict(row) if row else None


def record_push(sub_id, notice_id, status, message=""):
    with get_conn() as conn:
        conn.execute(
            """INSERT OR REPLACE INTO push_log
               (subscription_id, notice_id, status, message, created_at) VALUES (?,?,?,?,?)""",
            (sub_id, notice_id, status, message,
             datetime.now().strftime("%Y-%m-%d %H:%M:%S")))


def count_today_pushes(sub_id):
    """统计某订阅当日成功推送的公告数（用于免费额度限流）。"""
    today = datetime.now().strftime("%Y-%m-%d")
    with get_conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM push_log WHERE subscription_id=? "
            "AND status='success' AND created_at LIKE ?",
            (sub_id, today + "%")).fetchone()
    return row["n"] if row else 0
