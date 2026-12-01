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
| 采集 | requests + BeautifulSoup | 可插拔采集器，限速 + 重试 |

## 已实现功能

- **首页**：数据统计、近 14 日趋势图、地区/行业 TOP 榜、四类精选标讯
- **列表检索**：关键词（标题/全文）、公告类型、地区、时间范围、行业多维筛选 + 分页
- **详情页**：公告正文、元数据、原始来源跳转、同类推荐
- **商机订阅**：按关键词/地区/类型配置订阅
- **开放接口**：`/api/notices`、`/api/stats`、`/api/collect`
- **路由对齐**：`/search/invitedBidSearch`、`/search/winBidSearch`、`/detail/{id}` 等与原站一致

## 快速开始

```bash
pip install -r requirements.txt
python init_data.py      # 初始化数据库 + 灌入 320 条示例数据
python app.py            # 启动服务 http://127.0.0.1:5000
```

## 数据来源与合规说明

1. **示例数据**：`collectors/seed.py` 生成贴近真实分布的演示数据，默认开启，保证原型开箱即用。
2. **真实采集器**：
   - `collectors/ccgp.py`：中国政府采购网（默认关闭，站点有频繁访问拦截）
   - `collectors/ggzy.py`：全国公共资源交易平台（默认关闭，接口不稳定）
3. **启用真实源前请务必**：
   - 阅读并遵守目标网站的 `robots.txt` 与服务条款；
   - 配置代理池并将采集间隔调到 3 秒以上，避免对官方站点造成压力；
   - 仅采集公开信息，不采集需登录/授权的内容；
   - 遵守《数据安全法》《个人信息保护法》，不存储敏感个人信息。
4. 本平台展示的信息仅供参考，**招标文件请以各官方平台发布版本为准**。

## 目录结构

```
tender-radar/
├── app.py                 # Flask 路由与接口
├── database.py            # 数据层：建表/去重/检索/统计
├── config.py              # 配置与参数映射
├── init_data.py           # 初始化脚本
├── collectors/            # 采集器框架与各信源适配器
│   ├── base.py            # 基类：限速、重试、字段标准化
│   ├── seed.py            # 示例数据生成器
│   ├── ccgp.py            # 政府采购网
│   └── ggzy.py            # 公共资源交易平台
├── templates/             # Jinja2 页面
├── static/                # CSS/JS
└── data/tender.db         # SQLite 数据库（运行后生成）
```

## 扩展建议

- 接入更多企业采购门户：在 `collectors/` 新增适配器并注册到 `__init__.py`
- 定时采集：用 APScheduler 或系统 cron 定时调用 `/api/collect`
- 全文检索：数据量上来后迁移到 Elasticsearch
- 订阅推送：接入邮件/微信模板消息，比对新增 hash 触发通知
