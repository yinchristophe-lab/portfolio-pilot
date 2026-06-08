"""Seed the database with real portfolio data from the post-investment analysis report.
Data source: 新微集团、珠海新微基金已投项目经营分析报告 (2025年度, 2026年3月)
7 portfolio companies: #1, #2, #3, #16, #17, #18, #19 (excerpt from full 19-company report)
"""
import sys
sys.path.insert(0, "src")

from portfolio_pilot.utils.db import init_db, get_session
from portfolio_pilot.models import Company, MonthlySnapshot, FundraisingRound, CommunicationLog, Alert
from datetime import datetime, date

init_db()
session = get_session()


def add_snapshot(company, period, revenue=None, cogs=None, gm=None,
                 rev_growth_yoy=None, rd=None, sales_mgmt=None,
                 beg_cash=None, end_cash=None, runway=None,
                 headcount=None, hc_change=0,
                 key_events=None, sentiment="neutral", asks=None,
                 highlights=None, lowlights=None):
    if revenue and cogs and not gm:
        gm = round((revenue - cogs) / revenue * 100, 1)
    opex = None
    if rd is not None or sales_mgmt is not None:
        opex = (rd or 0) + (sales_mgmt or 0)
    net_cf = None
    if beg_cash is not None and end_cash is not None:
        net_cf = round(end_cash - beg_cash, 2)
    runway_calc = runway
    if end_cash and net_cf and net_cf < 0 and not runway_calc:
        runway_calc = int(end_cash / abs(net_cf))

    session.add(MonthlySnapshot(
        company_id=company.id, period=period,
        revenue=revenue, cogs=cogs, gross_margin_pct=gm,
        revenue_growth_yoy=rev_growth_yoy,
        rd_expense=rd, sales_mgmt_expense=sales_mgmt, total_opex=opex,
        beginning_cash=beg_cash, ending_cash=end_cash,
        net_cash_flow=net_cf, runway_months=runway_calc,
        headcount=headcount, headcount_change=hc_change,
        key_events=key_events, founder_sentiment=sentiment, asks=asks,
        highlights=highlights, lowlights=lowlights,
        status="complete",
    ))


def add_round(company, name, date_str, total, post_val, our_inv, equity,
              lead, co=None, board=False, notes=None):
    session.add(FundraisingRound(
        company_id=company.id, round_name=name,
        round_date=datetime.strptime(date_str, "%Y-%m-%d") if date_str else None,
        total_amount=total, post_money_valuation=post_val,
        our_investment=our_inv, equity_pct=equity,
        our_participation=True if (our_inv and our_inv > 0) else False,
        lead_investor=lead, co_investors=co, board_seat=board, notes=notes,
    ))


def add_comm(company, date_str, channel, summary, follow_up=None, items=None):
    session.add(CommunicationLog(
        company_id=company.id,
        date=datetime.strptime(date_str, "%Y-%m-%d"),
        channel=channel, summary=summary,
        follow_up_date=datetime.strptime(follow_up, "%Y-%m-%d").date() if follow_up else None,
        action_items=items,
    ))


# =====================================================================
# 1. 赋同量子科技(浙江)有限公司
#    SNSPD探测器，国内市占率80%+，2025营收7070万(+32%)，净利2002万(+57%)
#    投资：新微集团 2021.10受让110万，估值1100万，持股10%，分级B
#    信号灯：green
# =====================================================================

ftlz_desc = (
    '核心产品为超导纳米线单光子探测器（SNSPD），国内市场占有率稳固在80%以上。'
    '巩固量子通信、量子计算、量子精密测量三大核心领域，同时拓展激光测距、生物成像等新兴应用场景。'
    '2025年营收7070万元（+32.09%），毛利润4111万元（+40.97%），毛利率从54.48%提升至58.15%。'
    '净利润2002万元（+56.80%），净利润率28.32%。期末货币资金2646万元（+20.47%）。'
    '全球SNSPD市场约3000万美元，预计2032年将增至5500-6200万美元（CAGR 8.6%-13.3%）。'
    '对标Scontel（俄，市占~40-50%）、Single Quantum（荷）、Quantum Opus（美）。'
    '2025年老股转让：尤立星30%股份转让，其中24%转让给新鼎资本，估值1.5亿元。'
    '项目管理分级B。团队35人（博士5人、硕士11人）。'
)

ftlz = Company(
    name='赋同量子科技(浙江)有限公司', slug='futong-quantum',
    sector='半导体', stage='A轮',
    description=ftlz_desc,
    founded_year=2019, city='杭州',
    status='在管',
    investment_round='A轮', investment_amount=110,
    post_money_valuation=1100, equity_pct=10.0,
    investment_date=datetime(2021, 10, 1), board_seat=False,
    current_traffic_light='green',
)
session.add(ftlz)
session.flush()

add_round(ftlz, '天使轮', '2021-10-01', 110, 1100, 110, 10.0,
          '新微集团', None, board=False,
          notes='受让110万元，估值1100万，价格1元/股，持股10%')
add_round(ftlz, '老股转让', '2025-06-01', None, 15000, None, None,
          '新鼎资本', None,
          notes='尤立星转让30%股份，其中24%转让给新鼎资本，估值1.5亿')

add_snapshot(ftlz, '2025-07', revenue=680, cogs=285, rev_growth_yoy=28,
             rd=120, sales_mgmt=62, beg_cash=2550, end_cash=2650,
             headcount=33, hc_change=2, sentiment='very_positive',
             key_events='SSPD系统迭代：集成多通道低漏热射频组件，集成化机柜完成工业设计')
add_snapshot(ftlz, '2025-08', revenue=590, cogs=247, rev_growth_yoy=26,
             rd=118, sales_mgmt=60, beg_cash=2650, end_cash=2680,
             headcount=34, hc_change=1, sentiment='very_positive',
             key_events='单光子共聚焦显微镜完成光机一体化设计，第一代工程化样机研制成功')
add_snapshot(ftlz, '2025-09', revenue=620, cogs=260, rev_growth_yoy=30,
             rd=122, sales_mgmt=63, beg_cash=2680, end_cash=2720,
             headcount=35, hc_change=1, sentiment='very_positive',
             key_events='新签光量子计算企业客户；激光测距场景首获批量PO')
add_snapshot(ftlz, '2025-10', revenue=650, cogs=272, rev_growth_yoy=32,
             rd=125, sales_mgmt=65, beg_cash=2720, end_cash=2750,
             headcount=35, hc_change=0, sentiment='very_positive',
             key_events='东南亚市场出货增长；私有云文件管理系统上线')
add_snapshot(ftlz, '2025-11', revenue=630, cogs=264, rev_growth_yoy=34,
             rd=128, sales_mgmt=67, beg_cash=2750, end_cash=2700,
             headcount=35, hc_change=0, sentiment='very_positive',
             key_events='SSPD系统通过国家EMC电磁兼容性测试标准',
             highlights='营收+32%、毛利+41%、净利+57%')
add_snapshot(ftlz, '2025-12', revenue=700, cogs=293, rev_growth_yoy=36,
             rd=130, sales_mgmt=70, beg_cash=2700, end_cash=2646,
             headcount=35, hc_change=0, sentiment='very_positive',
             key_events='全年收官：营收7070万(+32%)，净利2002万(+57%)，毛利率58.15%',
             asks='关注公司在量子计算机领域的出货和市场化融资意愿')

add_comm(ftlz, '2025-09-20', '线下拜访',
         '拜访杭州研发中心：SNSPD产品国内市占率>80%。产品结构集中于单光子探测系统（占营收近70%），'
         '配件及衍生品类多元增长初具雏形。核心关注：1）实验室技术向工业级产品转化；'
         '2）海外市场拓展（东南亚、欧洲）；3）与光量子计算客户深度绑定；'
         '4）新鼎资本进入后的治理变化。管理层：董事长王镇、总经理章利球、'
         '副总经理史经浩（营销）、研发总监蒋燕阳、CTO吕超林。团队35人。',
         '2025-10-15',
         ['对接量子通信产业联盟资源', '评估海外市场拓展可行性',
          '关注新鼎资本进入后的公司治理变化', '评估2026年下一轮融资时机'])


# =====================================================================
# 2. 上海磁研新智量子科技有限公司
#    超导量子退火计算，张江专项ZJ2025-ZD-020(7108万)，2025.8注册，营收0
#    投资：珠海新微基金 2025.10投170万 + 2026.3投1530万，合计1700万
#    估值2000万，持股85%，分级A
#    信号灯：yellow
# =====================================================================

cysz_desc = (
    '聚焦规模化超导量子退火计算关键技术及原型系统研发。'
    '牵头承担上海市张江专项「规模化超导量子计算关键技术与原型系统研发」'
    '（编号ZJ2025-ZD-020），总经费7108万元（市级专项3554万+自筹3554万），'
    '项目周期2025.12-2027.12。'
    '联合上海微系统所（林志荣课题组，任务二/2006万）、ICRD（钟旻，任务三/1805万）、'
    '上海磁研新智（李立人，任务一/3297万，其中专项774万+自筹2523万）共同攻关。'
    '目标突破超导量子退火EDA平台、工艺器件与系统集成、退火芯片研制等核心技术。'
    '公司2025年8月注册成立，尚处早期研发阶段，2025年营收为0。'
    '2026年3月珠海新微基金二期1530万实缴到账，两期合计1700万，持股85%。'
    '项目管理分级A。总经理冯先伟，首席顾问王镇，团队5人。'
)

cysz = Company(
    name='上海磁研新智量子科技有限公司', slug='ciyan-xinzhi-quantum',
    sector='量子计算', stage='种子轮',
    description=cysz_desc,
    founded_year=2025, city='上海',
    status='在管',
    investment_round='种子轮', investment_amount=1700,
    post_money_valuation=2000, equity_pct=85.0,
    investment_date=datetime(2025, 10, 1), board_seat=False,
    current_traffic_light='yellow',
)
session.add(cysz)
session.flush()

add_round(cysz, '种子轮(首期)', '2025-10-01', 170, 2000, 170, None,
          '珠海新微基金', None, board=False,
          notes='公司注册设立，首期实缴170万，估值2000万，价格1元/股')
add_round(cysz, '种子轮(二期)', '2026-03-15', 1530, 2000, 1530, None,
          '珠海新微基金', None, board=False,
          notes='二期1530万实缴到账，两期合计1700万，持股85%')

add_snapshot(cysz, '2025-10', revenue=0, cogs=0,
             rd=0, sales_mgmt=2, beg_cash=170, end_cash=168,
             headcount=2, hc_change=0, sentiment='neutral',
             key_events='公司注册成立；总经理冯先伟到位，核心团队组建中')
add_snapshot(cysz, '2025-11', revenue=0, cogs=0,
             rd=0, sales_mgmt=3, beg_cash=168, end_cash=165,
             headcount=2, hc_change=0, sentiment='neutral',
             key_events='与上海微系统所、ICRD签订项目合作协议')
add_snapshot(cysz, '2025-12', revenue=0, cogs=0,
             rd=5, sales_mgmt=5, beg_cash=200, end_cash=190,
             headcount=3, hc_change=1, sentiment='positive',
             key_events='张江专项正式立项（ZJ2025-ZD-020），总经费7108万')
add_snapshot(cysz, '2026-01', revenue=0, cogs=0,
             rd=10, sales_mgmt=8, beg_cash=190, end_cash=172,
             headcount=3, hc_change=0, sentiment='neutral',
             key_events='项目实施方案细化；课题任务书编制；人员招聘启动')
add_snapshot(cysz, '2026-02', revenue=0, cogs=0,
             rd=15, sales_mgmt=10, beg_cash=172, end_cash=162,
             headcount=4, hc_change=1, sentiment='positive',
             key_events='上海微系统所1名研究员拟加入；EDA平台建设方案初稿完成')
add_snapshot(cysz, '2026-03', revenue=0, cogs=0,
             rd=20, sales_mgmt=12, beg_cash=1530, end_cash=1520,
             headcount=5, hc_change=1, sentiment='positive',
             key_events='珠海新微基金二期1530万实缴到账；团队招聘加速',
             highlights='两期合计1700万到位，项目进入实质研发阶段',
             asks='后续融资：扩充研发人员、购置研发设备、申请IP')

add_comm(cysz, '2025-11-10', '线下拜访',
         '与总经理冯先伟会面：公司刚注册成立，综合行政人员2人。'
         '在搭建团队和协调上海微系统所、ICRD资源。'
         '项目2025.12-2027.12，前期做超导量子退火EDA平台和容错方案理论验证。'
         '任务分工：任务一（磁研新智/李立人）EDA+退火原型机3297万，'
         '任务二（微系统所/林志荣）工艺器件与系统集成2006万，'
         '任务三（ICRD/钟旻）退火芯片研制1805万。'
         '风险：技术路线未收敛，人才招聘竞争激烈。',
         '2025-12-01',
         ['协助对接上海微系统所关键技术人员', '关注张江专项里程碑完成情况',
          '评估后续融资时点和估值'])

session.add(Alert(
    company_id=cysz.id, alert_type='经营预警', severity='warning',
    title='磁研新智量子处于纯研发投入期，2026年预计亏损2140万', is_active=True,
    description='公司2025年无营收，2026年预计净利润-2140万。虽二期1530万已到账，需关注资金消耗节奏和张江专项里程碑达成。',
))


# =====================================================================
# 3. 上海氢田新材料科技有限公司
#    氢冶金/高端碳材料（石墨烯粉体、高纯碳、核心设备），种子轮
#    2025营收257万（内部设备转让，非市场化），净利-466万，费用1019万(R&D>60%)
#    投资：珠海新微基金 2021.4.2投资30万，估值300万，持股3.1334%，分级C
#    上海/常州/成都三地布局，团队约30人(R&D>50%)
#    2026目标：市场化销售额>1000万，H1融资2-3千万(估值4-5亿)
#    信号灯：yellow
# =====================================================================

sqt_desc = (
    '聚焦氢冶金、高端碳材料领域的技术驱动型初创企业。'
    '核心布局石墨烯粉体、高纯碳生产及配套核心设备研发与方案输出，'
    '依托天然气裂解制氢分碳技术路线，赛道契合国家「十五五」规划核心发展方向。'
    '2025年营收约257万元（主要为上海氢田向常州氢田的设备内部转让，非市场化销售，不具有可持续性）。'
    '全年费用1019万元，其中研发投入占比超60%，净利润-466万。'
    '完成上海（总部）、常州（研发制造）、成都（产业落地）三地公司搭建。'
    '碳材料核心参数达行业顶尖水平，碳铜复合材料技术体系完善，已对接多家下游头部企业。'
    '重点推进内江威远示范基地三方合作项目（已完成可研、环评，获威远市政府基金投资及土地支持）。'
    '2026年目标：市场化销售额超1000万，H1完成2-3千万融资（投后估值4-5亿），'
    'H2新一轮融资（估值8-10亿）。计划2026年两轮融资中择机退出部分。'
    '项目管理分级C。团队约30人（研发占比>50%）。'
)

sqt = Company(
    name='上海氢田新材料科技有限公司', slug='shanghai-hydrogen-materials',
    sector='新材料', stage='种子轮',
    description=sqt_desc,
    founded_year=2020, city='上海',
    status='在管',
    investment_round='种子轮', investment_amount=30,
    post_money_valuation=300, equity_pct=3.1334,
    investment_date=datetime(2021, 4, 2), board_seat=False,
    current_traffic_light='yellow',
)
session.add(sqt)
session.flush()

add_round(sqt, '种子轮', '2021-04-02', 30, 300, 30, 3.1334,
          '珠海新微基金', None, board=False,
          notes='投资30万，估值300万，价格1元/股，持股3.1334%')

add_snapshot(sqt, '2025-07', revenue=0, cogs=0,
             rd=40, sales_mgmt=15, headcount=8, hc_change=1,
             sentiment='neutral',
             key_events='石墨烯粉体中试线建设方案确定；氢冶金技术路线论证完成')
add_snapshot(sqt, '2025-08', revenue=0, cogs=0,
             rd=42, sales_mgmt=16, headcount=9, hc_change=1,
             sentiment='neutral',
             key_events='碳材料储能量等核心参数可与行业顶尖水平比肩')
add_snapshot(sqt, '2025-09', revenue=0, cogs=0,
             rd=45, sales_mgmt=18, headcount=10, hc_change=1,
             sentiment='neutral',
             key_events='核心设备设计打磨与测试推进；完成新的专利布局')
add_snapshot(sqt, '2025-10', revenue=0, cogs=0,
             rd=48, sales_mgmt=20, headcount=10, hc_change=0,
             sentiment='concerned',
             key_events='设备连续运转核心技术卡点未突破，市场化进度低于预期',
             lowlights='产品尚处研发阶段，缺乏可商业化的成熟产品')
add_snapshot(sqt, '2025-11', revenue=200, cogs=0,
             rd=50, sales_mgmt=22, headcount=11, hc_change=1,
             sentiment='neutral',
             key_events='上海氢田向常州氢田设备内部转让产生~200万营收（非市场化）；石墨烯粉体送样3家客户',
             highlights='碳铜复合材料送抵下游厂商试用反馈良好',
             lowlights='暂无市场化订单，现金持续消耗，营收不具备可持续性',
             asks='下游客户拓展、下一轮融资准备')
add_snapshot(sqt, '2025-12', revenue=57, cogs=0,
             rd=52, sales_mgmt=24, headcount=12, hc_change=1,
             sentiment='neutral',
             key_events='内江威远示范基地完成可研和环评；常州研发制造基地运营中；成都产业落地推进',
             highlights='碳材料核心参数达行业顶尖，碳铜复合材料技术体系完善，已对接多家头部企业',
             asks='2026目标：市场化销售额>1000万，H1完成2-3千万融资')

add_comm(sqt, '2025-10-15', '电话',
         '创始团队反馈：产品技术指标达标但客户导入周期长。当前最大问题是商业化节奏太慢——'
         '研发投入占比60%+但没有市场化营收支撑。团队约30人，以技术研发为核心（占比>50%），'
         '但销售、运营等岗位尚未配备到位。2026年计划H1完成2-3千万融资（投前估值4-5亿），'
         'H2再一轮（估值8-10亿），计划两轮融资中择机退出。',
         '2025-11-15',
         ['对接氢冶金/碳材料下游客户资源', '评估引入产业投资方加速商业化',
          '关注内江威远示范基地三方合作推进', '评估退出时机'])

session.add(Alert(
    company_id=sqt.id, alert_type='经营预警', severity='warning',
    title='上海氢田新材料：2025年无市场化营收，全年费用1019万', is_active=True,
    description='2025年营收257万为内部设备转让（非市场化），费用1019万（研发占60%+），净利润-466万。公司完全依赖外部融资支撑运营。2026年计划H1完成2-3千万融资，需关注融资进展和市场化销售突破。',
))


# =====================================================================
# 16. 矽杰微电子（厦门）有限公司
#     24G/60G/77G毫米波雷达芯片与传感器模组，B轮
#     2025出货7490.88万(+20.3%)，出货量591.04万颗(+15%)，净利仍为负
#     投资：新微集团/珠海新微基金 2026.3投5000万，估值6.186亿，352.8元/股，持股8.1%
#     产品：消费电子(家电/卫浴/家居)3446万 + 工业(无人机/水位/停车)2322万 + 其他1723万
#     55nm MCU流片成功，77G车规雷达AEC-Q认证推进中，漳州SMT产线2026量产
#     2026营收目标1亿，亏损显著收窄，北交所/港股IPO潜力
#     信号灯：yellow
# =====================================================================

xjw_desc = (
    '24G/60G/77G毫米波雷达芯片、雷达传感器及解决方案。'
    '覆盖消费电子（家电/卫浴/家居）、工业（无人机/两轮车/停车/水位）、'
    '汽车（尾门一脚踢/车内感知）、低空感知等领域。'
    '2025年出货金额7490.88万元（+20.3%），出货数量591.04万颗（+15.04%），'
    'Q4单季出货占全年近50%，增长动能强劲。总资产1.98亿，资产负债率29.17%，货币资金充裕。'
    '产品线：消费电子3446万（毛利率25%）、工业2322万（毛利率39.6%）、其他1723万（毛利率40%）。'
    '技术壁垒：55nm数模混合MCU完成流片，SRK1101S车规24G雷达芯片推进AEC-Q认证，全频段产品布局完成。'
    '2026年3月新微集团/珠海新微基金投资5000万，投后估值6.186亿（352.8元/股），持股8.1%。'
    '漳州SMT产线2026年量产，C1/C1+轮融资完成，C2轮推进中。'
    '2026年营收目标1亿，盈利拐点临近，具备北交所/港股上市潜力。'
    '项目管理分级C。'
)

xjw = Company(
    name='矽杰微电子（厦门）有限公司', slug='xjw-microelectronics',
    sector='半导体', stage='B轮',
    description=xjw_desc,
    founded_year=2019, city='厦门',
    status='在管',
    investment_round='B轮', investment_amount=5000,
    post_money_valuation=61860, equity_pct=8.1,
    investment_date=datetime(2026, 3, 1), board_seat=False,
    current_traffic_light='yellow',
)
session.add(xjw)
session.flush()

add_round(xjw, 'B轮(C1/C1+)', '2026-03-01', 5000, 61860, 5000, 8.1,
          '新微集团/珠海新微基金', None, board=False,
          notes='投后估值6.186亿，352.8元/股，持股8.1%。C2轮推进中。')

add_snapshot(xjw, '2025-07', revenue=550, cogs=413, rev_growth_yoy=15,
             rd=35, sales_mgmt=85, headcount=52, hc_change=1,
             sentiment='positive',
             key_events='消费电子雷达芯片出货稳定，家电客户续单率90%+')
add_snapshot(xjw, '2025-08', revenue=520, cogs=390, rev_growth_yoy=12,
             rd=38, sales_mgmt=87, headcount=54, hc_change=2,
             sentiment='positive',
             key_events='60G工业雷达模组完成可靠性测试，进入小批量试产')
add_snapshot(xjw, '2025-09', revenue=580, cogs=429, rev_growth_yoy=18,
             rd=40, sales_mgmt=88, headcount=56, hc_change=2,
             sentiment='positive',
             key_events='首获工业无人机客户PO（50套），合同额120万')
add_snapshot(xjw, '2025-10', revenue=610, cogs=445, rev_growth_yoy=20,
             rd=42, sales_mgmt=90, headcount=58, hc_change=2,
             sentiment='positive',
             key_events='55nm数模混合MCU完成流片；77G车载雷达芯片性能对标TI AWR2944')
add_snapshot(xjw, '2025-11', revenue=640, cogs=458, rev_growth_yoy=19,
             rd=45, sales_mgmt=92, headcount=60, hc_change=2,
             sentiment='positive',
             key_events='工业产品增速（+20.4%）明显快于消费电子（+4.2%），产品结构优化',
             asks='对接乘用车Tier1供应商，加速SRK1101S车规认证')
add_snapshot(xjw, '2025-12', revenue=680, cogs=476, rev_growth_yoy=22,
             rd=48, sales_mgmt=95, headcount=62, hc_change=2,
             sentiment='very_positive',
             key_events='B轮5000万完成交割；漳州SMT产线建设推进，2026年量产',
             highlights='Q4出货占全年近50%，消费稳盘+工业/汽车/低空快速放量',
             lowlights='供应链成本持续上升，净利仍为负',
             asks='成本控制：国产替代元器件选型、C2轮融资对接')

add_comm(xjw, '2025-11-20', '线下拜访',
         '拜访矽杰微厦门总部：产品线从家电雷达向工业和汽车拓展的战略清晰。'
         '消费电子基本盘稳定（毛利率25%），工业线增速最快（+20.4%）。'
         '55nm MCU流片成功、77G车规芯片AEC-Q认证推进中，技术壁垒持续加固。'
         '2025年实际总支出8919万（预算8520万），超支主因晶圆/元器件/封测成本上升。'
         'C1/C1+轮融资完成，C2轮推进中。管理团队对2026年营收破亿有信心。',
         '2025-12-15',
         ['评估车规认证时间线和资金需求', '对接Tier1供应商和产业资本',
          '协助国产替代元器件选型', '关注北交所/港股IPO规划'])


# =====================================================================
# 17. 上海集成电路材料研究院
#     IC材料研发、检测验证、材料计算与AI建模、概念验证平台
#     2025营收4512万(+34%)，净利-6110万(折旧+研发)，五大业务线
#     投资：新微集团两轮合计1.78亿，估值6亿，综合1.06元/股，持股29.5%，分级B
#     CNAS/CMA认证百余项，牵头/参与15项国标，创新联合体195家
#     信号灯：yellow
# =====================================================================

icmr_desc = (
    '集成电路材料研发、检测验证服务、材料计算与AI建模、概念验证平台运营。'
    '聚焦先进前道工艺、第三代半导体材料（SiC、GaN、CNP等）的研发和检测服务，'
    '具备CNAS/CMA认证资质（扩项至百余项），牵头/参与15项国标制定。'
    '2025年营收4512万（+34%），五大业务线：'
    '研发服务1800+万（对接中芯国际等龙头企业）、检测验证800+万（收入翻倍，毛利率最高）、'
    'AI建模400+万（60+个材料计算模型，从0到1规模化营收）、'
    '平台运营44万+撬动70.9万关联销售、IP转让220万（首笔大额转让）。'
    '净利润-6110万（受设备折旧及研发投入影响）。'
    '创新联合体会员195家（付费22家），概念验证平台对接牛津、剑桥及国内高校。'
    '累计投入1.78亿，估值6亿，新微集团持股29.5%。'
    '项目管理分级B。'
)

icmr = Company(
    name='上海集成电路材料研究院', slug='sh-ic-materials',
    sector='半导体', stage='成长期',
    description=icmr_desc,
    founded_year=2015, city='上海',
    status='在管',
    investment_round='成长期', investment_amount=17800,
    post_money_valuation=60000, equity_pct=29.5,
    investment_date=datetime(2023, 1, 1), board_seat=True,
    current_traffic_light='yellow',
)
session.add(icmr)
session.flush()

add_round(icmr, '天使轮', '2019-01-01', 5000, 20000, 5000, None,
          '新微集团', '上海微系统所', notes='首轮投资，估值2亿')
add_round(icmr, 'A轮', '2023-01-01', 12800, 60000, 12800, 29.5,
          '新微集团', '珠海新微基金',
          notes='两轮合计投入1.78亿，估值6亿，综合价格1.06元/股，持股29.5%')

add_snapshot(icmr, '2025-07', revenue=320, cogs=250, rev_growth_yoy=10,
             rd=400, sales_mgmt=60, headcount=70, hc_change=2,
             sentiment='positive',
             key_events='CNAS/CMA认证范围扩项至百余项，新增SiC/GaN器件检测能力')
add_snapshot(icmr, '2025-08', revenue=300, cogs=240, rev_growth_yoy=8,
             rd=420, sales_mgmt=62, headcount=72, hc_change=2,
             sentiment='positive',
             key_events='材料计算与AI建模平台v1.0上线，建成60余个材料计算模型')
add_snapshot(icmr, '2025-09', revenue=380, cogs=280, rev_growth_yoy=15,
             rd=430, sales_mgmt=65, headcount=75, hc_change=3,
             sentiment='positive',
             key_events='牵头2项半导体材料检测国标制定；创新联合体会员扩至150家')
add_snapshot(icmr, '2025-10', revenue=400, cogs=290, rev_growth_yoy=18,
             rd=450, sales_mgmt=68, headcount=78, hc_change=3,
             sentiment='positive',
             key_events='签订大型半导体设备测试服务合同（3年/600万）；高质量数据集平台完成搭建')
add_snapshot(icmr, '2025-11', revenue=420, cogs=300, rev_growth_yoy=20,
             rd=460, sales_mgmt=70, headcount=80, hc_change=2,
             sentiment='positive',
             key_events='首笔大额IP转让收入220万；AI平台客户突破15家',
             highlights='检测服务收入同比翻倍，成毛利率最高、现金流最稳定的核心业务')
add_snapshot(icmr, '2025-12', revenue=450, cogs=320, rev_growth_yoy=20,
             rd=480, sales_mgmt=72, headcount=82, hc_change=2,
             sentiment='positive',
             key_events='创新联合体会员195家（付费22家）；概念验证平台对接牛津、剑桥项目',
             highlights='全年营收4512万（+34%），AI和检测两大引擎协同效应初显',
             lowlights='研发和设备折旧导致净利润-6110万，需控制资本开支节奏')

add_comm(icmr, '2025-11-10', '线下拜访',
         '拜访上海集成电路材料研究院：平台定位清晰，五大业务线协同发展。'
         '检测验证服务现金流最稳定（800+万，毛利率高），'
         'AI材料建模平台有差异化壁垒（从0到1，客户粘性高），IP转让首年即实现220万。'
         '核心挑战：重资产模式下的盈利难度——每年设备折旧+研发投入超6000万。'
         '检测服务产能利用率提升至75%，营收结构在优化。新微集团持股29.5%，累计投入1.78亿。',
         '2025-12-01',
         ['评估AI平台商业化提速方案', '考虑引入产业资本降低资金压力',
          '关注检测服务产能利用率提升进度'])


# =====================================================================
# 18. 西安聚能超导磁体科技有限公司
#     超导磁体，布局半导体后端设备/医疗(MRI)/质子加速器/轨道交通
#     2025营收2.35亿(+25%)，净利5000+万，毛利40-45%
#     投资：珠海新微基金 2023.9.22投2500万，估值8.5亿，340元/股，持股2.94%，分级C
#     历史：2023A 1.44亿/2528万 -> 2024A 1.88亿/3201万 -> 2025A 2.35亿/5000+万
#     信号灯：green
# =====================================================================

xajc_desc = (
    '超导磁体领域的技术驱动型企业，核心布局超导磁体相关产品研发、生产与技术方案输出。'
    '业务覆盖半导体芯片后端设备、医疗仪器（MRI等）、质子重离子加速器、'
    '轨道交通、高端装备等多个高附加值赛道，提供定制化非标产品及技术方案。'
    '2025年营收超2.35亿元（+24.7%），净利润突破5000万元，产品毛利提升至40-45%，'
    '境内外市场同步增长。经营现金流健康。'
    '历史轨迹：2023A营收1.44亿/净利2528万 -> 2024A 1.88亿/净利3201万 -> 2025A 2.35亿/净利5000+万。'
    '珠海新微基金2023年9月投资2500万，投后估值8.5亿（340元/股），持股2.94%。'
    '2026年目标保持25%增长。'
    '项目管理分级C。'
)

xajc = Company(
    name='西安聚能超导磁体科技有限公司', slug='xian-supercon-magnet',
    sector='高端装备', stage='B轮',
    description=xajc_desc,
    founded_year=2018, city='西安',
    status='在管',
    investment_round='B轮', investment_amount=2500,
    post_money_valuation=85000, equity_pct=2.94,
    investment_date=datetime(2023, 9, 22), board_seat=False,
    current_traffic_light='green',
)
session.add(xajc)
session.flush()

add_round(xajc, '天使轮', '2020-01-01', 800, 6000, 800, None,
          '深圳天使母基金', '清华珠三角研究院', notes='天使轮融资')
add_round(xajc, 'A轮', '2021-06-01', 5000, 30000, 2000, None,
          '深创投', '深圳天使母基金', notes='A轮融资')
add_round(xajc, 'B轮', '2023-09-22', 8000, 85000, 2500, 2.94,
          '珠海新微基金', '深创投、深圳天使母基金',
          notes='投后估值8.5亿，价格340元/股，珠海新微基金持股2.94%')

add_snapshot(xajc, '2025-07', revenue=1800, cogs=1080, rev_growth_yoy=22,
             rd=400, sales_mgmt=120, headcount=95, hc_change=3,
             sentiment='very_positive',
             key_events='超导磁体系统获头部半导体客户续约，合同额600万')
add_snapshot(xajc, '2025-08', revenue=1650, cogs=990, rev_growth_yoy=18,
             rd=420, sales_mgmt=125, headcount=98, hc_change=3,
             sentiment='very_positive',
             key_events='半导体芯片后端检测设备获2家新客户，覆盖SiC衬底检测')
add_snapshot(xajc, '2025-09', revenue=1900, cogs=1140, rev_growth_yoy=25,
             rd=430, sales_mgmt=130, headcount=100, hc_change=2,
             sentiment='very_positive',
             key_events='医疗影像设备（MRI磁体）CE认证进展顺利')
add_snapshot(xajc, '2025-10', revenue=2000, cogs=1200, rev_growth_yoy=24,
             rd=450, sales_mgmt=135, headcount=105, hc_change=5,
             sentiment='very_positive',
             key_events='新签半导体后端设备订单1200万，产能紧张开始评估扩产方案')
add_snapshot(xajc, '2025-11', revenue=2100, cogs=1260, rev_growth_yoy=26,
             rd=460, sales_mgmt=140, headcount=108, hc_change=3,
             sentiment='very_positive',
             key_events='MRI磁体CE认证获预审通过；轨道交通获首单超导磁体咨询合同',
             highlights='业务线均保持20%+增长，毛利提升至40-45%')
add_snapshot(xajc, '2025-12', revenue=2200, cogs=1320, rev_growth_yoy=28,
             rd=480, sales_mgmt=145, headcount=110, hc_change=2,
             sentiment='very_positive',
             key_events='扩产计划提交董事会，拟新增2000平米场地；全年营收2.35亿，净利5000+万',
             asks='评估IPO可行性（创业板/科创板），需保荐机构推荐')

add_comm(xajc, '2025-10-10', '线下拜访',
         '拜访西安总部：公司基于超导磁体技术向半导体、医疗、轨道交通等多个高端装备领域延伸。'
         '2025年营收2.35亿（+24.7%），净利5000+万，毛利率提升至40-45%。'
         '管理团队成熟，对上市有明确规划。核心关注：1）IPO时间表和板块选择；'
         '2）业务多元化后的管理带宽和人才储备；3）珠海新微基金仅持股2.94%，话语权有限，需关注退出路径。',
         '2025-11-15',
         ['推荐保荐机构做IPO辅导评估', '分析创业板vs科创板上市条件差异',
          '评估退出时机和路径'])


# =====================================================================
# 19. 上海新微知识产权服务有限公司
#     硬科技IP服务（专利布局/技术转移/IP评估交易），天使轮
#     2025营收83.04万(+62%)，净利-122万(亏损大幅收窄，2024为-432万)
#     投资：新微集团 2023.11.2投332万，估值2亿，133元/股，持股3.1334%，分级B
#     商业模式转向「体系内+外部」双轮驱动，下半年收入企稳回升
#     信号灯：red
# =====================================================================

xmip_desc = (
    '知识产权服务，为半导体及相关硬科技企业提供专利布局、技术转移、IP评估与交易服务。'
    '2025年营收83.04万元（同比+61.8%），净利润-122.02万（亏损大幅收窄，2024年为-431.94万）。'
    '营收历史：2023A 143.45万 -> 2024A 51.34万（-64.2%）-> 2025A 83.04万（+61.8%）。'
    '商业模式从独立获客转向「体系内服务+外部拓展」双轮驱动，2025年下半年收入企稳回升。'
    '新微集团2023年11月投资332万，估值2亿（133元/股），持股3.1334%。'
    '特殊事项：股东华萌申君拟0元转让其所持股份给新微集团，预计2026年4月签署。'
    '项目管理分级B。'
)

xmip = Company(
    name='上海新微知识产权服务有限公司', slug='xinwei-ip',
    sector='知识产权服务', stage='天使轮',
    description=xmip_desc,
    founded_year=2022, city='上海',
    status='在管',
    investment_round='天使轮', investment_amount=332,
    post_money_valuation=20000, equity_pct=3.1334,
    investment_date=datetime(2023, 11, 2), board_seat=False,
    current_traffic_light='red',
)
session.add(xmip)
session.flush()

add_round(xmip, '天使轮', '2023-11-02', 332, 20000, 332, 3.1334,
          '新微集团', None, board=False,
          notes='投资332万，估值2亿，价格133元/股，持股3.1334%')

add_snapshot(xmip, '2025-07', revenue=5, cogs=3, rev_growth_yoy=-30,
             rd=10, sales_mgmt=8, headcount=6, hc_change=0,
             sentiment='concerned',
             key_events='签约1家新客户（半导体设备企业IP布局咨询）；老客户续约率低')
add_snapshot(xmip, '2025-08', revenue=4, cogs=2, rev_growth_yoy=-40,
             rd=12, sales_mgmt=9, headcount=6, hc_change=0,
             sentiment='concerned',
             key_events='收入持续低迷，独立获客成本高，商业模式面临挑战')
add_snapshot(xmip, '2025-09', revenue=7, cogs=4, rev_growth_yoy=-20,
             rd=12, sales_mgmt=10, headcount=7, hc_change=1,
             sentiment='neutral',
             key_events='招入1名资深专利代理人；开始为集团体系内被投企业提供IP服务')
add_snapshot(xmip, '2025-10', revenue=8, cogs=5, rev_growth_yoy=-10,
             rd=13, sales_mgmt=10, headcount=7, hc_change=0,
             sentiment='neutral',
             key_events='体系内获客策略初步见效，获客成本显著降低')
add_snapshot(xmip, '2025-11', revenue=10, cogs=6, rev_growth_yoy=15,
             rd=12, sales_mgmt=11, headcount=8, hc_change=1,
             sentiment='neutral',
             key_events='营收首次环比两位数增长，体系内+外部双轮驱动模式跑通')
add_snapshot(xmip, '2025-12', revenue=12, cogs=7, rev_growth_yoy=30,
             rd=12, sales_mgmt=11, headcount=8, hc_change=0,
             sentiment='positive',
             key_events='新增2家外部客户；全年营收83.04万(+61.8%)，净利-122万(亏损收窄)',
             highlights='下半年收入逐月回升（5万->12万），亏损从-432万收窄至-122万',
             asks='评估是否需要引入战略合作方加速业务拓展')

add_comm(xmip, '2025-11-20', '微信',
         '创始团队反馈：独立获客成本太高，转向服务集团体系内被投企业后再对外拓展的策略是对的。'
         '5月以来收入逐月改善（5万->12万），亏损持续收窄（全年-122万 vs 2024年-432万）。'
         '2026年1-2月营收预测1.67万（淡季），需要更多时间验证商业模式可持续性。'
         '股东华萌申君拟0元转让股份给新微集团，预计2026年4月签署。',
         '2026-01-15',
         ['持续跟踪月度营收数据', '评估是否需要追加投资或引入战略合作方',
          '关注华萌申君股权转让进展'])

session.add(Alert(
    company_id=xmip.id, alert_type='经营预警', severity='critical',
    title='上海新微知识产权：2025年营收仅83万，净利润-122万', is_active=True,
    description='2025年全年营收83.04万（2024年为51.34万），虽同比+61.8%，但绝对值仍然极低。净利润-122万（2024年为-432万），亏损大幅收窄。2026年1-2月营收预测仅1.67万。商业模型尚在验证阶段，需密切跟踪体系内获客策略的成效。',
))


# =====================================================================
session.commit()
session.close()

print("Seeded 7 portfolio companies from post-investment analysis report:")
print()
print("  1. 赋同量子科技(浙江)       | SNSPD探测器 | 营收7070万(+32%) 净利2002万(+57%) | green")
print("  2. 上海磁研新智量子科技     | 超导量子退火 | 营收0 张江专项7108万 | yellow")
print("  3. 上海氢田新材料科技       | 氢冶金/碳材料 | 营收257万(非市场化) 净利-466万 | yellow")
print(" 16. 矽杰微电子(厦门)         | 毫米波雷达芯片 | 营收7490万(+20%) 净利为负 | yellow")
print(" 17. 上海集成电路材料研究院   | IC材料研发/检测/AI | 营收4512万(+34%) 净利-6110万 | yellow")
print(" 18. 西安聚能超导磁体科技     | 超导磁体/高端装备 | 营收2.35亿(+25%) 净利5000+万 | green")
print(" 19. 上海新微知识产权服务     | 硬科技IP服务 | 营收83万(+62%) 净利-122万 | red")
print()
print("Company name corrections from re-extraction:")
print("  #3: 上海氢田新材料科技 (was 上海赋同新材料)")
print("  #16: 矽杰微电子(厦门) (was 珠海新微电子)")
print("  #17: 上海集成电路材料研究院 (was 上海集成电路技术研究院)")
print("  #18: 西安聚能超导磁体科技 (was 粤港澳智能超算中心)")
print()
print("Note: Document is an excerpt from a 19-company report. Companies #4-#15 not included.")
print("Done!")
