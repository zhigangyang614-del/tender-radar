# -*- coding: utf-8 -*-
"""示例数据生成器：构造贴近真实分布的招标数据，保证原型开箱即用。

数据结构与真实采集器完全一致，后续接入真实源只需替换 collect()。
"""
import random
from datetime import datetime, timedelta
from collections import OrderedDict

from config import PROVINCES, INDUSTRIES
from .base import BaseCollector

CITIES = OrderedDict([
    ("北京", ["北京市"]), ("上海", ["上海市"]), ("天津", ["天津市"]), ("重庆", ["重庆市"]),
    ("河北", ["石家庄", "唐山", "邯郸", "保定", "廊坊"]),
    ("江苏", ["南京", "苏州", "无锡", "常州", "南通"]),
    ("浙江", ["杭州", "宁波", "温州", "嘉兴", "金华"]),
    ("广东", ["广州", "深圳", "东莞", "佛山", "珠海"]),
    ("山东", ["济南", "青岛", "烟台", "潍坊", "临沂"]),
    ("河南", ["郑州", "洛阳", "新乡", "南阳", "商丘"]),
    ("四川", ["成都", "绵阳", "德阳", "宜宾", "泸州"]),
    ("湖北", ["武汉", "宜昌", "襄阳", "荆州", "黄冈"]),
    ("湖南", ["长沙", "株洲", "湘潭", "衡阳", "岳阳"]),
    ("安徽", ["合肥", "芜湖", "蚌埠", "阜阳", "滁州"]),
    ("福建", ["福州", "厦门", "泉州", "漳州", "莆田"]),
    ("陕西", ["西安", "宝鸡", "咸阳", "榆林", "延安"]),
    ("辽宁", ["沈阳", "大连", "鞍山", "抚顺", "锦州"]),
    ("江西", ["南昌", "赣州", "九江", "上饶", "宜春"]),
    ("广西", ["南宁", "柳州", "桂林", "玉林", "百色"]),
    ("云南", ["昆明", "曲靖", "大理", "玉溪", "红河"]),
    ("贵州", ["贵阳", "遵义", "六盘水", "安顺", "毕节"]),
    ("山西", ["太原", "大同", "临汾", "运城", "长治"]),
    ("内蒙古", ["呼和浩特", "包头", "鄂尔多斯", "赤峰", "通辽"]),
    ("黑龙江", ["哈尔滨", "齐齐哈尔", "大庆", "牡丹江", "佳木斯"]),
    ("吉林", ["长春", "吉林", "四平", "通化", "延边"]),
    ("甘肃", ["兰州", "天水", "酒泉", "张掖", "庆阳"]),
    ("海南", ["海口", "三亚", "儋州", "琼海", "文昌"]),
    ("新疆", ["乌鲁木齐", "克拉玛依", "喀什", "伊犁", "昌吉"]),
    ("宁夏", ["银川", "吴忠", "石嘴山", "固原", "中卫"]),
    ("青海", ["西宁", "海东", "格尔木", "德令哈", "玉树"]),
    ("西藏", ["拉萨", "日喀则", "昌都", "林芝", "山南"]),
])

BUYERS = [
    "XX市第一人民医院", "XX市教育局", "XX市住房和城乡建设局", "XX市自然资源局",
    "XX市交通运输局", "XX市生态环境局", "XX大学", "XX职业技术学院",
    "XX市税务局", "XX市市场监督管理局", "XX区人民政府办公室", "XX市供水集团",
    "XX市燃气集团有限公司", "XX市轨道交通集团", "XX市城市投资发展有限公司",
    "XX电力有限公司", "XX烟草专卖局", "XX市人民检察院", "XX市中级人民法院",
    "XX县农业农村局", "XX市文化和旅游局", "XX市体育局", "XX市民政局",
]

AGENCIES = [
    "XX招标代理有限公司", "XX工程咨询有限公司", "XX政府采购中心",
    "XX国际招标有限公司", "XX项目管理有限公司", "XX造价咨询有限公司",
    "XX市公共资源交易中心", "XX中招国际招标有限公司",
]

SOURCES = ["中国政府采购网", "全国公共资源交易平台", "浙江省公共资源交易服务平台",
           "广东省政府采购网", "江苏省公共资源交易平台", "央企采购平台",
           "深圳市政府采购中心", "山东省公共资源交易网", "企业采购公告"]

PROJECTS = {
    "房屋建筑": ["新建综合楼工程施工", "老旧小区改造项目", "产业园 standard 厂房建设项目",
             "学校教学楼改扩建工程", "医院门诊楼装修改造工程", "保障性住房建设项目"],
    "市政工程": ["城市道路提升改造工程", "雨污分流管网建设工程", "老旧供水管网改造项目",
             "城市园林绿化提升工程", "智慧路灯建设项目", "人行道改造工程"],
    "交通运输": ["国道改造工程施工", "农村公路提质改造工程", "公交驿站建设项目",
             "高速公路机电系统维护", "停车场建设项目", "交通安全设施工程"],
    "医疗卫生": ["医用核磁共振设备采购", "全自动生化分析仪采购项目", "医疗耗材集中采购项目",
             "医院信息化系统建设", "救护车采购项目", "院感防控设备采购"],
    "教育装备": ["智慧校园设备采购项目", "多媒体教学设备采购", "实验室仪器设备采购",
             "校园安防监控系统建设", "课桌椅采购项目", "图书馆藏书采购"],
    "水利工程": ["水库除险加固工程", "河道综合治理工程", "灌区节水改造项目",
             "防洪堤朋友圈建设工程", "水土保持工程", "水文监测站点建设"],
    "电力能源": ["变电站电气设备采购", "配电网改造工程", "光伏发电项目EPC总承包",
             "储能系统设备采购", "电力监控系统升级", "充电桩基础设施建设项目"],
    "环保绿化": ["生活垃圾转运站设备采购", "污水处理厂提标改造工程", "环卫车辆采购项目",
             "空气质量监测站点建设", "园林绿化养护服务", "土壤修复工程"],
    "弱电安防": ["视频监控系统建设项目", "门禁系统升级改造", "网络系统集成项目",
             "数据中心机房建设", "消防系统改造工程", "综合布线工程"],
    "机械设备": ["工程机械设备采购", "电梯采购及安装项目", "中央空调系统采购",
             "发电机组采购项目", "起重设备采购", "农业机械设备采购"],
    "办公文教": ["办公设备集中采购", "打印复印设备采购", "办公家具采购项目",
             "公车维修保养服务", "物业服务采购项目", "审计服务项目"],
    "通讯电子": ["通信设备采购项目", "视频会议系统建设", "服务器及存储设备采购",
             "网络交换设备采购", "政务专线服务项目", "UPS电源采购"],
    "农林牧渔": ["高标准农田建设项目", "农机设备采购项目", "森林防火监测系统",
             "农产品质量检测设备", "畜牧养殖设备采购", "种子采购项目"],
    "能源化工": ["化工原料采购项目", "锅炉设备改造工程", "燃气管网建设项目",
             "煤炭采购项目", "实验室设备采购", "储罐建设项目"],
    "服装布料": ["工作服采购项目", "校服采购项目", "安防制服采购", "床上用品采购"],
    "其他": ["法律服务项目", "会议服务采购项目", "宣传片制作服务", "劳务派遣服务项目",
           "第三方检测服务", "咨询服务采购项目"],
}

NOTICE_TEMPLATES = {
    "招标公告": [
        "{proj}招标公告", "{proj}公开招标公告", "{proj}竞争性磋商公告",
        "{proj}询价公告", "{proj}公开询价采购公告", "关于{proj}的招标公告",
        "{proj}（二次）招标公告", "{proj}采购公告",
    ],
    "中标信息": [
        "{proj}中标结果公告", "{proj}中标公告", "{proj}成交结果公告",
        "{proj}合同公示", "【{proj}】中标候选人公示", "{proj}评标结果公示",
    ],
    "招标变更": [
        "{proj}更正公告", "{proj}澄清修改公告", "关于{proj}的变更公告",
        "{proj}延期公告", "{proj}招标无效公告",
    ],
    "招标预告": [
        "{proj}招标预告", "{proj}采购需求公示", "关于{proj}的意向公开",
    ],
    "候选人公示": [
        "{proj}中标候选人公示", "{proj}评标结果公示", "{proj}定标候选人公示",
    ],
    "采购意向": [
        "{buyer}-{short}", "{buyer}采购意向公开", "{buyer}单位采购意向",
    ],
    "拟建项目": [
        "{proj}", "{proj}（拟建）", "{proj}项目建议书审批公示",
    ],
}

CONTENT_TEMPLATE = """一、项目基本情况
项目编号：{pid}
项目名称：{title}
采购方式：{method}
预算金额：{budget}
采购需求：{proj}，具体内容详见采购文件。
合同履行期限：合同签订生效之日起{duration}日历天。
本项目不接受联合体投标。

二、申请人的资格要求
1. 满足《中华人民共和国政府采购法》第二十二条规定；
2. 落实政府采购政策需满足的资格要求：本项目专门面向中小企业采购；
3. 本项目的特定资格要求：投标人须具备相关行业资质，并在人员、设备、资金等方面具有相应的履约能力。

三、获取采购文件
时间：{pub} 至 {end}，每天上午 09:00 至 12:00，下午 14:00 至 17:00（北京时间）。
地点：{source} 线上获取。
方式：供应商登录平台自行下载电子采购文件。

四、响应文件提交
截止时间：{deadline}（北京时间）
地点：通过 {source} 在线提交。

五、公告期限
自本公告发布之日起 5 个工作日。

六、其他补充事宜
1. 本次公告在 {source} 上发布；
2. 供应商认为采购文件使自己的权益受到损害的，可以在获取采购文件之日起 7 个工作日内以书面形式向采购人或采购代理机构提出质疑。

七、对本次采购提出询问，请按以下方式联系
1. 采购人信息：{buyer}
2. 采购代理机构信息：{agency}
3. 项目联系方式：详见采购文件。
"""


class SeedCollector(BaseCollector):
    name = "seed"
    description = "示例数据生成器（保证原型开箱即用）"

    def collect(self, count=320, **kwargs):
        random.seed(20261201)
        items = []
        today = datetime.now().date()
        provinces = [p for p in PROVINCES if p != "全国" and p not in ("香港", "澳门", "台湾")]

        # 类型分布：贴近真实平台
        type_weights = ["招标公告"] * 46 + ["中标信息"] * 22 + ["采购意向"] * 12 + \
                       ["拟建项目"] * 9 + ["招标变更"] * 6 + ["候选人公示"] * 3 + ["招标预告"] * 2

        for i in range(count):
            ntype = random.choice(type_weights)
            industry = random.choice(INDUSTRIES)
            province = random.choice(provinces)
            city = random.choice(CITIES.get(province, [province + "市"]))
            buyer = random.choice(BUYERS).replace("XX", province if random.random() < 0.5 else city)
            agency = random.choice(AGENCIES).replace("XX", province if random.random() < 0.5 else city)
            source = random.choice(SOURCES)

            proj = random.choice(PROJECTS[industry])
            if "standard" in proj:
                proj = proj.replace("standard", "标准化")
            if "朋友圈" in proj:
                proj = proj.replace("朋友圈", "配套")

            tmpl = random.choice(NOTICE_TEMPLATES[ntype])
            if ntype == "采购意向":
                short = random.choice(["办公设备采购", "信息化系统建设", "维修保养服务",
                                       "工程改造项目", "专业技术服务", "医用耗材采购"])
                title = tmpl.format(buyer=buyer, short=short)
            else:
                title = tmpl.format(proj=proj, buyer=buyer)

            publish = today - timedelta(days=random.choices(
                range(0, 90), weights=[30] + [2] * 89)[0])
            pub_str = publish.strftime("%Y-%m-%d")
            budget_val = random.choice([45, 80, 120, 200, 350, 500, 800, 1200, 2500, 5000, 8600])
            budget = f"{budget_val}.{random.randint(0,99):02d}万元"

            pid = f"{province[:2]}{publish.strftime('%Y%m%d')}{random.randint(1000,9999)}"
            method = random.choice(["公开招标", "竞争性磋商", "询价采购", "竞争性谈判", "询比采购", "单一来源采购"])
            duration = random.choice([30, 45, 60, 90, 120, 180, 365])
            end_date = publish + timedelta(days=random.randint(5, 20))
            deadline = end_date + timedelta(days=random.randint(1, 10))

            content = CONTENT_TEMPLATE.format(
                pid=pid, title=title, method=method, budget=budget, proj=proj,
                pub=pub_str, end=end_date.strftime("%Y-%m-%d"),
                deadline=deadline.strftime("%Y-%m-%d %H:%M"), source=source,
                buyer=buyer, agency=agency, duration=duration,
            )

            date_id = publish.strftime("%Y%m%d")
            items.append(self.normalize({
                "source_id": f"seed-{date_id}-{random.randint(100000,999999)}",
                "source_name": source,
                "title": title,
                "notice_type": ntype,
                "province": province,
                "city": city,
                "industry": industry,
                "publish_date": pub_str,
                "budget": budget,
                "buyer": buyer,
                "agency": agency,
                "content": content,
                "detail_url": f"/detail/{date_id}_{random.randint(100000,999999)}",
                "is_important": 1 if random.random() < 0.08 else 0,
            }))
        return items
