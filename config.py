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

# 采集器开关：真实源默认关闭（有反爬/需授权），示例源开启以保证原型可运行
COLLECTOR_SETTINGS = {
    # 稳定真实源：财政部政府采购网主站静态公告列表，直连、免密钥、官方合规。
    "ccgp_gov": {"enabled": True, "params": {"pages": 2, "max_details": 50},
                 "note": "中国政府采购网（www.ccgp.gov.cn）中央+地方公开招标/中标公告"},
    "seed": {"enabled": False, "count": 320, "note": "示例数据，仅调试兜底用，默认关闭"},
    "ccgp": {"enabled": False, "note": "旧搜索接口有反爬，已由 ccgp_gov 替代"},
    "ggzy": {"enabled": False, "note": "全国公共资源交易平台接口不稳定"},
    "qianlima": {"enabled": False, "note": "商业聚合站，仅作结构参考，不采集"},
}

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
        # 真实源：每天采集公开招标+中标公告（中央+地方），增量入库后自动推送订阅
        {"collector": "ccgp_gov", "trigger": "interval", "interval_minutes": 180, "enabled": True,
         "params": {"pages": 2, "max_details": 80}},
        {"collector": "ccgp_gov", "trigger": "cron", "cron": "0 3 * * *", "enabled": True,
         "params": {"pages": 3, "max_details": 120}},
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
