# -*- coding: utf-8 -*-
"""项目配置：数据源、检索参数映射、站点信息。"""
import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "tender.db")

SITE_NAME = "招采雷达"
SITE_SUBTITLE = "全国招投标与采购信息聚合平台"
SITE_DESCRIPTION = "聚合政府采购、公共资源交易与企业采购公告，提供招标/中标/采购意向/拟建项目检索与订阅服务。"

# 与乙方宝对齐的公告分类代码
NOTICE_TYPES = {
    "1": "招标公告",
    "2": "中标信息",
    "3": "招标变更",
    "4": "招标预告",
    "5": "候选人公示",
    "6": "采购意向",
    "7": "拟建项目",
    "8": "行业公告",   # 平台通知/行业动态（中国招标投标公共服务平台等）
}
NOTICE_TYPE_NAMES = {v: k for k, v in NOTICE_TYPES.items()}

# 招标进度
INVITED_BID_TYPES = {
    "1": "正在招标",
    "2": "已中标",
    "3": "全部",
    "4": "审批项目",
}

# 时间范围（天）
TIME_RANGES = {"1": 1, "2": 3, "3": 7, "4": 30, "5": 90, "6": 365}

PROVINCES = [
    "全国", "北京", "上海", "天津", "重庆", "河北", "山西", "辽宁", "吉林", "黑龙江",
    "江苏", "浙江", "安徽", "福建", "江西", "山东", "河南", "湖北", "湖南", "广东",
    "海南", "四川", "贵州", "云南", "陕西", "甘肃", "青海", "内蒙古", "广西", "西藏",
    "宁夏", "新疆", "香港", "澳门", "台湾",
]

INDUSTRIES = [
    "房屋建筑", "市政工程", "交通运输", "医疗卫生", "教育装备", "水利工程",
    "电力能源", "环保绿化", "弱电安防", "机械设备", "办公文教", "通讯电子",
    "农林牧渔", "能源化工", "服装布料", "其他",
]

# 采集器配置：url 为用户提供的原始入口，便于逐源核对。
# 真实源均为官方公开页面/接口，直连、免密钥；有反爬或需人机验证的入口已在
# 对应采集器里改用等价的公开接口（见各采集器文件头说明）。
COLLECTOR_SETTINGS = {
    # 稳定真实源：财政部政府采购网主站静态公告列表
    "ccgp_gov": {"enabled": True, "params": {"pages": 2, "max_details": 50},
                 "url": "http://www.ccgp.gov.cn/cggg/",
                 "note": "中国政府采购网 中央+地方公开招标/中标公告"},

    # ↓ 2026-12-02 接入的 6 个招标网址（“、”分隔的每个网址各为一个独立源）
    "ccgp_yunnan": {
        "enabled": True,
        "url": "http://www.ccgp-yunnan.gov.cn/page/procurement/procurementList.html",
        "params": {"levels": ["1", "2"], "types": ["1", "2", "9"], "max_details": 16},
        "note": "云南省政府采购网；列表页接口有滑块验证码，改用首页公开接口 + 静态正文页",
    },
    "ggzy_yn": {
        "enabled": True,
        "url": "https://ggzy.yn.gov.cn/homePage#/tradeHall/tradeList",
        "params": {"pages": 2, "page_size": 20, "area_code": "001", "max_details": 16},
        "note": "云南省公共资源交易信息网·交易大厅（Vue SPA 官方 JSON 接口）",
    },
    "ggzy_yn_km": {
        "enabled": True,
        "url": "https://ggzy.yn.gov.cn/ynggfwpt-home-web/#/homePage?page=km",
        "params": {"pages": 4, "page_size": 20, "area_code": "002", "max_details": 16},
        "note": "云南省公共资源交易信息网·昆明分站（同接口按昆明地域过滤、扩大翻页）",
    },
    "cebpub": {
        "enabled": True,
        "url": "https://www.cebpubservice.com/",
        "params": {"max_details": 18},
        "note": "中国招标投标公共服务平台；检索页有阿里云 WAF + 滑块验证，采集公开平台公告/行业动态栏目",
    },
    "chinalco": {
        "enabled": True,
        "url": "https://chxz.chinalco.com.cn/gywm/gsgg/",
        "params": {"pages": 3},
        "note": "中铝集团·驰宏锌锗采购公告（静态 CMS，原文为 PDF）",
    },
    "yn_airport": {
        "enabled": True,
        "url": "https://hc.ynairport.com/ynjccms//category/purchaseListNew.html?dates=300&categoryId=2&tenderMethod=00&page=1",
        "params": {"pages": 3},
        "note": "云南机场集团电子交易平台；采购列表页为 JS 异步，改用同站静态公告列表页",
    },

    "seed": {"enabled": False, "count": 320, "note": "示例数据，仅调试兜底用，默认关闭"},
    "ccgp": {"enabled": False, "note": "旧搜索接口有反爬，已由 ccgp_gov 替代"},
    "ggzy": {"enabled": False, "note": "全国公共资源交易平台接口不稳定"},
    "qianlima": {"enabled": False, "note": "商业聚合站，仅作结构参考，不采集"},
}

# 公网冷启动（空库）时只跑这些采集器，避免一次性跑全部源导致启动超时；
# 其余数据源由定时任务在启动后逐步补全。
STARTUP_COLLECTORS = ["ccgp_gov"]

HTTP_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9",
}

# 代理池配置：默认关闭，必须配置至少一个源才启用。
# 三种源类型：
#   static - 内联列表：{"type": "static", "items": ["http://1.2.3.4:8080", ...]}
#   api    - HTTP 接口：{"type": "api", "url": "https://your-proxy-api/pull?num=20"}
#   file   - 本地文件：{"type": "file", "path": "data/proxies.txt"}
PROXY_SETTINGS = {
    "enabled": False,
    "strategy": "round_robin",   # round_robin | random | least_failed
    "max_fail": 3,               # 失败达此次数则禁用该代理
    "check_interval": 300,       # 健康检查间隔（秒）
    "check_timeout": 8,
    "check_url": "http://httpbin.org/ip",
    "source_timeout": 10,
    "source_cache_seconds": 600,
    "sources": [
        # 免费代理源（GitHub 社区维护，免注册，纯文本 IP:PORT；2026-12-01 实测可用）
        {"type": "api", "url": "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt"},
        {"type": "api", "url": "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt"},
    ],
}

# 定时任务配置：默认只跑示例源，真实源需手动开启并配置代理。
# 触发方式：interval（每 interval_minutes 分钟）或 cron（cron 表达式）。
SCHEDULER_SETTINGS = {
    "enabled": True,
    "timezone": "Asia/Shanghai",
    "run_on_start": False,
    "jobs": [
        # 中国政府采购网：每 3 小时 + 每天 03:00 全量增量
        {"collector": "ccgp_gov", "trigger": "interval", "interval_minutes": 180, "enabled": True,
         "params": {"pages": 2, "max_details": 80}},
        {"collector": "ccgp_gov", "trigger": "cron", "cron": "0 3 * * *", "enabled": True,
         "params": {"pages": 3, "max_details": 120}},
        # 新增 6 源：间隔错开 5 分钟，避免同一时刻并发抓取全部站点
        {"collector": "ccgp_yunnan", "trigger": "interval", "interval_minutes": 185, "enabled": True,
         "params": {"levels": ["1", "2"], "types": ["1", "2", "9"], "max_details": 20}},
        {"collector": "ggzy_yn", "trigger": "interval", "interval_minutes": 190, "enabled": True,
         "params": {"pages": 2, "page_size": 20, "area_code": "001", "max_details": 20}},
        {"collector": "ggzy_yn_km", "trigger": "interval", "interval_minutes": 195, "enabled": True,
         "params": {"pages": 4, "page_size": 20, "area_code": "002", "max_details": 20}},
        {"collector": "cebpub", "trigger": "interval", "interval_minutes": 200, "enabled": True,
         "params": {"max_details": 20}},
        {"collector": "chinalco", "trigger": "interval", "interval_minutes": 205, "enabled": True,
         "params": {"pages": 3}},
        {"collector": "yn_airport", "trigger": "interval", "interval_minutes": 210, "enabled": True,
         "params": {"pages": 3}},
        {"collector": "seed", "trigger": "interval", "interval_minutes": 60, "enabled": False,
         "params": {"count": 200}},
    ],
}

# 订阅推送配置
# 通道：serverchan（微信，每天5条免费）/ pushplus（微信，每天200条）/ wecom_bot（企业微信群机器人）/ console（仅日志，测试用）
PUSH_SETTINGS = {
    "enabled": True,
    "lookback_days": 7,     # 扫描近 N 天的公告（1/3/7/30/90/365）
    "scan_limit": 100,      # 每次扫描的公告上限
    "max_per_run": 5,       # 每个订阅每日最多推送条数，防止刷屏
    "default_channel": "serverchan",
    # 网站公网地址：配置后，推送里的详情链接变为可点击的绝对地址（微信可跳转）。
    # 留空时推送仅显示正文摘要（微信点开消息即可看内容，无需公网）。
    # 例："https://tender.example.com"
    "public_base_url": "https://tender-radar-68809.app.workbuddy.host",
    # SendKey / token 建议存到每条订阅里，或通过环境变量注入：
    #   SERVERCHAN_KEY、PUSHPLUS_TOKEN、WECOM_BOT_KEY
}
