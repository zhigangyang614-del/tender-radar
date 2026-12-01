# 招采雷达（tender-radar）

一个参照乙方宝招标网（yfbzb.com）底层结构实现的**招投标信息聚合平台原型**。

## 这个项目是什么

乙方宝这类网站本身并不生产招标数据，而是把**政府采购网、公共资源交易平台、各地交易中心、企业采购公告**等公开信源采集、结构化、去重后，提供检索与订阅服务。真正的招标文件在官方平台，站点只是信息中介。

本原型完整复刻了这条链路：

```
公开信源 → 采集器 → 结构化清洗 → SQLite 去重入库 → Web 检索/筛选/订阅
```

## 技术栈

沿用原站风格的服务端渲染架构：

| 层 | 选型 | 说明 |
|---|---|---|
| 前端 | Jinja2 模板 + 原生 CSS/JS | 对应原站 jQuery + Bootstrap + Mustache 的服务端渲染模式 |
| 后端 | Python Flask | 对应原站 Java/Spring 的 MVC 路由 |
| 存储 | SQLite（WAL 模式） | hash 去重、分类/地区/时间索引 |
| 采集 | requests + BeautifulSoup | 可插拔采集器，限速 + 指数退避重试 |
| 代理 | proxy_pool.py | 多源代理池，健康检查 + 失败剔除 + 三种选路策略 |
| 调度 | APScheduler | 定时增量采集 + 代理健康检查 + 推送触发，支持 interval / cron |
| 推送 | notifier.py | Server酱 / PushPlus / 企业微信机器人，增量去重防骚扰 |

## 已实现功能

- **7 个真实公开信源**：中国政府采购网、云南省政府采购网、云南省公共资源交易信息网（省本级/昆明）、
  中国招标投标公共服务平台、中铝集团、云南机场集团，全部真实数据、无示例数据
- **首页**：数据统计、近 14 日趋势图、地区/行业 TOP 榜、四类精选标讯
- **列表检索**：关键词（标题/全文）、公告类型、地区、时间范围、行业多维筛选 + 分页
- **详情页**：公告正文、元数据、原始来源跳转、同类推荐
- **商机订阅**：按关键词/地区/类型配置订阅
- **开放接口**：`/api/notices`、`/api/stats`、`/api/collect`
- **代理池**：多源加载、健康检查、失败自动剔除、失败换代理重试
- **定时任务**：按 interval / cron 周期采集，增量入库，任务状态可查
- **路由对齐**：`/search/invitedBidSearch`、`/search/winBidSearch`、`/detail/{id}` 等与原站一致

## 快速开始

```bash
pip install -r requirements.txt
python init_data.py      # 初始化数据库 + 从政府采购网采真实公告
python app.py            # 启动服务 http://127.0.0.1:5000（定时任务随服务内嵌启动）
# 手动触发任一数据源（默认用 COLLECTOR_SETTINGS 里的参数，可用 params 覆盖）：
# curl -X POST http://127.0.0.1:5000/api/collect -H "Content-Type: application/json" \
#   -d '{"collector":"yn_airport","params":{"pages":5}}'
# 一次性灌入全部已启用数据源：python init_data.py
```

单独运行定时调度器（不启动 Web）：

```bash
python scheduler.py      # 前台常驻，Ctrl+C 退出
```

## 代理池配置

代理池**默认关闭**。在 `config.py` 的 `PROXY_SETTINGS` 中配置源后才会启用：

```python
PROXY_SETTINGS = {
    "enabled": True,
    "strategy": "round_robin",   # round_robin | random | least_failed
    "max_fail": 3,               # 失败 3 次自动禁用
    "check_interval": 300,       # 健康检查间隔（秒）
    "check_url": "http://httpbin.org/ip",
    "source_cache_seconds": 600, # API 源缓存时间（秒）
    "sources": [
        # 免费代理源（GitHub 社区维护，免注册，纯文本 IP:PORT 列表）
        {"type": "api", "url": "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt"},
        {"type": "api", "url": "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt"},
        {"type": "static", "items": ["http://1.2.3.4:8080"]},  # 你自己的固定代理
        {"type": "file", "path": "data/proxies.txt"},
    ],
}
```

> **实测说明**：上面两个 GitHub 免费源在 2026-12-01 可直接访问，分别返回约 1500 / 1800 条
> `IP:PORT`。免费代理质量参差不齐（存活期短、可能被目标站封禁），平台会自动探活、失败剔除、
> 换代理重试。生产环境建议接付费代理 API（`{"type": "api", "url": "带密钥的提取接口"}`）。

三种代理源：
- **static**：内联 IP 列表，适合少量固定代理；
- **api**：从 HTTP 接口拉取，响应文本中正则提取 `IP:PORT`，适合动态代理池；
- **file**：从本地文件读取，每行一个 `IP:PORT`，适合手工维护。

采集器请求失败时会自动报告代理失败、换下一个代理重试，并按 1s → 2s → 4s 指数退避。管理接口：

| 接口 | 方法 | 说明 |
|---|---|---|
| `/api/proxies` | GET | 查看代理池状态与各节点健康度 |
| `/api/proxies/reload` | POST | 重新加载代理源 |
| `/api/proxies/health` | POST | 立即触发健康检查 |

## 定时任务配置

在 `config.py` 的 `SCHEDULER_SETTINGS` 中配置。示例：

```python
SCHEDULER_SETTINGS = {
    "enabled": True,
    "timezone": "Asia/Shanghai",
    "run_on_start": False,       # 启动时是否立即采集一次
    "jobs": [
        {"collector": "seed", "trigger": "interval", "interval_minutes": 60,
         "enabled": True, "params": {"count": 200}},
        {"collector": "ccgp", "trigger": "cron", "cron": "0 3 * * *",
         "enabled": False, "params": {"days": 1, "pages": 3}},
    ],
}
```

- `trigger=interval`：每 `interval_minutes` 分钟执行一次；
- `trigger=cron`：cron 表达式，如 `0 3 * * *` 表示每天 03:00；
- `params` 原样传给采集器的 `collect()`，支持 `count`、`pages`、`days`、`keyword` 等。

任务执行结果写入 `crawl_log` 表。查看任务状态：`GET /api/scheduler`。

## 订阅推送到微信

采集到新标后，按订阅规则（关键词 / 地区 / 公告类型）自动推送到微信。三种通道：

| 通道 | 获取密钥 | 免费额度 | 配置 |
|---|---|---|---|
| Server酱（默认） | sct.ftqq.com 微信扫码登录，拿 `SCT` 开头的 SendKey | 5 条/天 | 环境变量 `SERVERCHAN_KEY` 或订阅里填 |
| PushPlus | pushplus.plus 微信扫码登录，拿 token | 200 条/天 | 环境变量 `PUSHPLUS_TOKEN` |
| 企业微信群机器人 | 群设置 → 添加机器人 → 复制 Webhook 的 key | 20 条/分钟 | 环境变量 `WECOM_BOT_KEY` |
| console | 无需密钥 | — | 仅打印日志，用于本地验证链路 |

**快速上手**：
```bash
# 1. 设置密钥（以 Server酱为例）
#    Linux/macOS / 临时：
export SERVERCHAN_KEY=SCT你的密钥
#    Windows 持久化（写入用户环境变量，重启后依然生效）：
#    PowerShell: [Environment]::SetEnvironmentVariable("SERVERCHAN_KEY","SCT你的密钥","User")
#    注意：应用会从注册表兜底读取该变量，写入后无需重启应用即可生效。

# 2. 网页订阅：访问 http://127.0.0.1:5000/subscribe
#    填关键词/地区/类型，通道选 Server酱，密钥留空（自动读环境变量）

# 3. 或调 API 订阅
curl -X POST http://127.0.0.1:5000/api/subscriptions \
  -H "Content-Type: application/json" \
  -d '{"name":"江苏医疗商机","keywords":"医用 医疗","province":"江苏","notice_types":["1"],"channel":"serverchan"}'

# 4. 测试通道是否打通（发一条测试消息到微信）
curl -X POST http://127.0.0.1:5000/api/subscriptions/1/test

# 5. 手动触发一次推送检查
curl -X POST http://127.0.0.1:5000/api/push/run
```

推送逻辑在 `notifier.py`：
- 定时任务采集到**新增**公告后自动触发（见 `scheduler.run_collector_job`）；
- 同一公告对同一订阅**只推一次**（`push_log` 唯一约束），失败的下次重试；
- `max_per_run`（默认 5）是**每个订阅每日上限**，多次调用会扣减当日已推额度，
  防止定时任务高频触发超出免费额度（Server酱 5 条/天）；
- 密钥不落库：订阅里可留空，应用按「进程环境变量 → Windows 注册表用户变量」顺序读取；
- 关键词为 ANY 匹配（空格分隔任一命中即可），地区/类型为 AND 条件。

**推送内容怎么点开看详情**：
- 默认推送里直接嵌入公告正文摘要（前 400 字），**点开微信消息即可看具体内容**，不依赖网站是否公网可访问；
- 想让消息里的标题变成可点击链接、跳到网站详情页：在 `config.PUSH_SETTINGS` 配 `"public_base_url": "https://你的域名"`，
  推送会自动把 `/detail/xxx` 拼成完整绝对地址。本地 `127.0.0.1` 无法在微信中打开，需先发布到公网。

管理接口：`GET /api/subscriptions`、`PUT|DELETE /api/subscriptions/{id}`。

## 数据来源与合规说明

### 已接入的 7 个真实信源（全部默认启用，无示例数据）

| # | 采集器 | 用户提供的入口 | 实际采集方式 | 备注 |
|---|---|---|---|---|
| 1 | `ccgp_gov` | www.ccgp.gov.cn/cggg/ | 财政部政府采购网主站静态列表 + 详情页 | 中央+地方公开招标/中标公告 |
| 2 | `ccgp_yunnan` | `http://www.ccgp-yunnan.gov.cn/page/procurement/procurementList.html` | 首页公开接口 `/api/firstpage/firstpage.gghtlist.svc` + `/ggInfo.html` 正文页 | 列表页 bootgrid 接口带滑块行为验证码（返回 406），**不采集该接口**，改用首页同款公开数据 |
| 3 | `ggzy_yn` | `https://ggzy.yn.gov.cn/homePage#/tradeHall/tradeList` | Vue SPA 官方 JSON 接口 `/ynggfwpt-home-api/`（4 个栏目 + 4 个详情接口） | 政府采购采购公告/中标结果、工程建设招标公告/中标结果 |
| 4 | `ggzy_yn_km` | `https://ggzy.yn.gov.cn/ynggfwpt-home-web/#/homePage?page=km` | 同上，按昆明地域关键词过滤并扩大翻页 | 昆明分站入口，与省本级源互补，同 guid 由 hash 去重 |
| 5 | `cebpub` | `https://www.cebpubservice.com/` | 主站静态栏目（平台公告 / 行业动态） | 「全国招标公告公示」检索页有阿里云 WAF + VAPTCHA 滑块人机验证，直连返回 405；**不绕过验证**，只采集公开静态栏目，正文多为图片，已提取原文图片链接 |
| 6 | `chinalco` | `https://chxz.chinalco.com.cn/gywm/gsgg/` | 静态 CMS 列表（含 `index_N.html` 翻页） | 公告原文为 PDF，详情链接直达 PDF 原件 |
| 7 | `yn_airport` | `https://hc.ynairport.com/ynjccms//category/purchaseListNew.html?dates=300&categoryId=2&tenderMethod=00&page=1` | 同站静态列表 `otherBulletinList.html` | 原入口列表由 JS 异步填充、服务端 HTML 无条目；详情页正文为内嵌 PDF 阅读器，链接直达官方页 |

**几点实现约定**：
- 所有源均为官方公开页面/接口，**免密钥、免登录、无需代理**，未绕过任何人机验证或访问控制；
- 每个入口在 `config.COLLECTOR_SETTINGS` 里保留 `url` 字段，便于逐源核对；
- 同一公告常在多平台同步发布，`database.upsert_notices()` 在 `hash`（source_id+标题+日期）之外，
  再做一次「标题 + 发布日期」跨源软去重，避免聚合结果出现重复条目；
- 新增公告类型 `8 = 行业公告`，用于平台通知/行业动态，不污染招标公告/中标信息等业务分类；
- 定时任务：7 个源各自每 3 小时左右增量采集（间隔错开 5 分钟避免并发），
  `ccgp_gov` 另加每天 03:00 全量补采；采集到新增后自动触发订阅推送；
- 公网冷启动（空库）只跑 `STARTUP_COLLECTORS` 白名单里的轻量源，避免启动超时，
  其余源由定时任务逐步补全，也可用 `POST /api/collect` 手动触发。

### 备用/示例源（默认关闭）
- `collectors/seed.py`：示例数据，仅调试兜底；
- `collectors/ccgp.py`：旧搜索接口（search 子域有反爬，已被 ccgp_gov 替代）；
- `collectors/ggzy.py`：全国公共资源交易平台（接口不稳定）。

### 合规
- 遵守目标网站 `robots.txt` 与服务条款；采集仅面向公开公告，逐请求限速 + 随机抖动；
- 仅采集公开信息，不采集需登录/授权内容，不破解或绕过人机验证；
- 遵守《数据安全法》《个人信息保护法》。
- 本平台展示的信息仅供参考，**招标文件请以各官方平台发布版本为准**（推送与详情页链接直达官方原文）。

## 目录结构

```
tender-radar/
├── app.py                 # Flask 路由与接口
├── database.py            # 数据层：建表/去重/检索/统计
├── config.py              # 配置与参数映射（含代理池/定时任务）
├── proxy_pool.py          # 代理池：多源加载、健康检查、选路策略
├── scheduler.py           # 定时任务调度器
├── notifier.py            # 订阅推送：微信通道 + 规则匹配 + 增量去重
├── init_data.py           # 初始化脚本
├── collectors/            # 采集器框架与各信源适配器
│   ├── base.py            # 基类：限速、代理、重试、字段标准化
│   ├── __init__.py        # 采集器注册表
│   ├── ccgp_gov.py        # 中国政府采购网主站
│   ├── ccgp_yunnan.py     # 云南省政府采购网
│   ├── ggzy_yn.py         # 云南省公共资源交易信息网（省本级 + 昆明）
│   ├── cebpub.py          # 中国招标投标公共服务平台
│   ├── chinalco.py        # 中铝集团·驰宏锌锗
│   ├── yn_airport.py      # 云南机场集团电子交易平台
│   ├── seed.py            # 示例数据生成器（默认关闭）
│   ├── ccgp.py            # 政府采购网旧搜索接口（已弃用）
│   └── ggzy.py            # 公共资源交易平台（默认关闭）
├── templates/             # Jinja2 页面
├── static/                # CSS/JS
└── data/tender.db         # SQLite 数据库（运行后生成）
```

## 扩展建议

- 接入更多企业采购门户：在 `collectors/` 新增适配器并注册到 `__init__.py`
- 全文检索：数据量上来后迁移到 Elasticsearch
- 订阅推送：接入邮件/微信模板消息，比对新增 hash 触发通知
- 代理源接入付费服务商：在 `PROXY_SETTINGS["sources"]` 增加对应 api 源即可
