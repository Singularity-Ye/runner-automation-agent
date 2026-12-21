"""Build the offline-ready Bear Run Autopilot course defense presentation HTML.

Design principles (aligned with editorial-web-craft):
- Zero meta-leakage, zero construction placeholders, zero SaaS button soup.
- Unified outer chrome across all 8 slides (warm archival paper + ink hairlines +
  khaki hover directory), with crisp technical white drafting boards + signal orange
  accents inside P03–P05 architecture/perception/decision diagrams.
- Pure single-screen PPT stage (Scheme A): zero nested scrollbars on P06 & P07,
  replacing vertical inner scrolls with clean case-rail / filmstrip switchers.
- Build-time prerendered Mermaid 13 SVGs in landscape aspect ratios + canvas focus mode.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

PRES_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = Path(os.environ.get("AETHERIC_WORKSPACE", PRES_DIR.parents[1]))
SHARED_DIR = WORKSPACE_ROOT / "study-workbenches" / "shared"
OUT_HTML = PRES_DIR / "bear_run_showcase.html"

if str(SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(SHARED_DIR))

from mermaid_prerender import render_mermaid_batch  # noqa: E402


DRAFTING_MERMAID_CONFIG = {
    "flowchart": {
        "useMaxWidth": False,
        "curve": "basis",
        "nodeSpacing": 28,
        "rankSpacing": 44,
        "padding": 12,
        "diagramPadding": 14,
    },
    "themeVariables": {
        "fontSize": "15px",
        "strokeWidth": "1.45px",
        "background": "#ffffff",
        "primaryColor": "#ffffff",
        "primaryTextColor": "#141619",
        "primaryBorderColor": "#141619",
        "mainBkg": "#ffffff",
        "nodeBorder": "#141619",
        "nodeTextColor": "#141619",
        "lineColor": "#141619",
        "arrowheadColor": "#141619",
        "edgeLabelBackground": "#ffffff",
        "flowchartEdgeLabelBackground": "#ffffff",
        "flowchartEdgeLabelColor": "#141619",
    },
}


# Landscape-friendly Mermaid diagrams (~1.3:1 to 1.6:1) so every label is legible without zooming
MERMAID_DIAGRAMS = {
    "arch_pipeline": {
        "code": """
flowchart LR
  LAUNCH["1. AI 沙箱启停控制<br/>自动启动与热重启脚本"]
  MUMU["2. 模拟器后台抓屏<br/>接口直取画面 · 不占桌面"]
  YOLO["3a. YOLO26n 识图<br/>16类物体与熊大三态"]
  GEO["3b. 跑道划分与场景判断<br/>推算左中右三道 · 区分关卡"]
  FSM["4. 五级状态机决策<br/>保命>道具>预判>吃币"]
  ADB["5. 常驻触控执行<br/>滑动 / 四连藤蔓长按"]
  BBOX["6. 撞车自动留证<br/>存死前140帧与日志"]
  AGENT["7. 智能体定闹钟自修<br/>看截图改逻辑 · 21项单测"]

  LAUNCH -->|拉起运行| MUMU
  MUMU --> YOLO --> FSM
  MUMU --> GEO --> FSM
  FSM -->|下发指令| ADB
  FSM -.->|失败留痕| BBOX
  BBOX -->|日志+截图| AGENT
  AGENT -.->|修完单测自动重启| LAUNCH
""",
        "config": {
            **DRAFTING_MERMAID_CONFIG,
            "flowchart": {
                "useMaxWidth": False,
                "curve": "basis",
                "nodeSpacing": 28,
                "rankSpacing": 38,
                "padding": 13,
                "diagramPadding": 16,
            },
            "themeVariables": {
                **DRAFTING_MERMAID_CONFIG["themeVariables"],
                "fontSize": "15px",
            },
        },
    },
    "hitl_flywheel": {
        "code": """
flowchart LR
  S1["路线一（传统老路）<br/>纯手工冷启动 · ~200帧基础障碍"]
  S2["路线二（推荐 · 智能预标）<br/>多模态大模型挑图+自动打初稿"]
  S3["3. 人工审核精修<br/>改错补漏 · 定下标准样本"]
  S4["4. 本地小模型批标<br/>自动框剩余帧 + 抽检"]
  S6["5. 渐进微调 v1→v6<br/>704帧16类 · mAP 92.6%"]
  S7["6. 实机遇新场景道具<br/>海滩/藤蔓/金币新难例"]

  S1 -->|新手/求稳手标| S3
  S2 -->|推荐 · 省力提效| S3
  S3 -->|喂给小模型| S4
  S3 -->|标准样本入库| S6
  S4 -->|复核扩增| S6
  S6 -->|部署长跑| S7
  S7 -.->|新场景持续回流扩标| S3

  style S2 fill:#ebf4ef,stroke:#1f6f54,stroke-width:2.4px
""",
        "config": {
            **DRAFTING_MERMAID_CONFIG,
            "flowchart": {
                "useMaxWidth": False,
                "curve": "basis",
                "nodeSpacing": 30,
                "rankSpacing": 32,
                "padding": 13,
                "diagramPadding": 14,
            },
            "themeVariables": {
                **DRAFTING_MERMAID_CONFIG["themeVariables"],
                "fontSize": "15.5px",
            },
        },
    },
    "decision_tree": {
        "code": """
flowchart LR
  IN["单帧感知<br/>16类 + 车道 + 场景"]
  T0{"一 · 特殊场景<br/>藤蔓/坐骑/腾空?"}
  T0_VINE["四连藤蔓节拍<br/>925/578/868/780ms"]
  T0_LOCK["状态保护锁<br/>2.2s无敌/落地解"]
  T1{"二 · 贴脸保命<br/>近障/挖掘机/巨石?"}
  T1_ACT["紧急避险<br/>跳/滚/单双步躲"]
  T15{"三 · 战略道具<br/>滑翔>箱>蛋>菇?"}
  T15_ACT["安全抢吃道具<br/>蘑菇近距护道"]
  T2{"四 · 远距预判<br/>前堵+中道校验?"}
  T2_ACT["提前换道<br/>同安全优先吃币"]
  T4{"五 · 走廊吃币<br/>净空或全宽跳段?"}
  T4_ACT["切入金币道<br/>边避障边连吃"]
  STAY["保持当前车道"]

  IN --> T0
  T0 -->|峡谷| T0_VINE
  T0 -->|坐骑/升空| T0_LOCK
  T0 -->|地面| T1
  T1 -->|危险| T1_ACT
  T1 -->|安全| T15
  T15 -->|可达| T15_ACT
  T15 -->|无| T2
  T2 -->|远阻| T2_ACT
  T2 -->|通畅| T4
  T4 -->|安全| T4_ACT
  T4 -->|原道优| STAY
""",
        "config": {
            **DRAFTING_MERMAID_CONFIG,
            "flowchart": {
                "useMaxWidth": False,
                "curve": "basis",
                "nodeSpacing": 24,
                "rankSpacing": 34,
                "padding": 10,
                "diagramPadding": 12,
            },
            "themeVariables": {
                **DRAFTING_MERMAID_CONFIG["themeVariables"],
                "fontSize": "14.5px",
            },
        },
    },
}


ARCH_NODES_DATA = {
    "MUMU": {
        "layer": "实机运行 · 后台抓屏",
        "title": "调用模拟器底层接口后台抓屏",
        "metric": "52.7 FPS",
        "metricSub": "约 18.9 ms / 次 · 切到后台照样自动跑",
        "role": "不依赖传统桌面录屏，而是直接调用 MuMu 模拟器底层画面接口取图（配合 ADB 后台发送触控）。就算把模拟器切到后台、自己在主屏干别的事，脚本照样能拿实机画面自动跑酷。",
        "io": "把干净无遮挡的实机画面同时送给 YOLO 识图与跑道/场景判断。",
    },
    "YOLO": {
        "layer": "内圈 · 唯一神经网络",
        "title": "YOLO26n 16 类目标与姿态识别",
        "metric": "2.0 ms",
        "metricSub": "5.22 MB 轻模型 · 验证集精度 92.6%",
        "role": "运行时唯一的深度学习模型：一次前向框出障碍物、强力道具、旋转金币，以及熊大奔跑、腾空、翻滚三种姿态。",
        "io": "输出画面中全部目标的位置、类别与置信度。",
    },
    "GEO": {
        "layer": "实机运行 · 跑道与场景判断",
        "title": "透视推算左中右三道 + 色调区分关卡",
        "metric": "1.0 ms",
        "metricSub": "经典几何与 OpenCV · 无需神经网络",
        "role": "画面中央那两道向地平线收拢的青色斜线（看起来像一个三角形）就是本模块画出的「三车道透视标尺」：靠木栈道接缝与海滩护栏拟合出左/中/右三条道，脚下绿点标记熊大当前车道；同时靠画面色调占比分辨森林、峡谷藤蔓或浅海。",
        "io": "把 YOLO 的 2D 框坐标精确翻译成「物体在第几条道、当前处于什么关卡」。",
    },
    "FSM": {
        "layer": "实机运行 · 状态机决策",
        "title": "五级优先级状态机",
        "metric": "0.1 ms",
        "metricSub": "确定性规则 · 每帧动作可追溯",
        "role": "结合动作时间窗过滤误判后，按「特殊场景 > 近距避险 > 战略道具 > 远距预判 > 顺路吃币」逐级输出动作。",
        "io": "输出具体操控指令（左/右/跳/滚/长按或保持）与决策原因。",
    },
    "ADB": {
        "layer": "内圈 · 触控执行",
        "title": "常驻 ADB 触控管道下发操作",
        "metric": "4.0 ms",
        "metricSub": "低延迟滑动 + 四连藤蔓精准长按",
        "role": "保持常驻触控通道发送滑动；遇到峡谷深谷时自动回放 4 根藤蔓的精准按压与松手节拍（925/578/868/780 ms）。",
        "io": "将决策转为游戏内真实手势；一旦撞车立刻触发外圈黑匣子。",
    },
    "BBOX": {
        "layer": "外圈 · 事故黑匣子",
        "title": "撞车自动留存死前 140 帧与决策日志",
        "metric": "前 140 帧",
        "metricSub": "原图 + 感知叠加图 + 逐帧决策日志",
        "role": "程序在内存中滚动缓存最近约 5 秒画面；一旦判定撞车结束，立刻落盘保存死前全过程证据，不靠人肉盯屏复现。",
        "io": "把完整事故现场交给后台 AI 智能体做根因排查。",
    },
    "AGENT": {
        "layer": "外圈 · 智能体定时巡检与自修",
        "title": "AI 智能体定闹钟排查日志并修补单测",
        "metric": "21 项全绿",
        "metricSub": "定时唤醒 → 看死前图改逻辑 → 跑通单测",
        "role": "智能体在后台挂好闹钟定时巡检：一旦发现翻车，直接读日志看死前截图定位根因，精准修补逻辑并写进 21 项边界回归测试防复发。",
        "io": "全部测试通过后，通知沙箱停旧启新，进入下一轮自动长跑验证。",
    },
    "LAUNCH": {
        "layer": "外圈 · 沙箱自动启停",
        "title": "AI 智能体在沙箱内自动停旧启新",
        "metric": "全自动闭环",
        "metricSub": "启动 → 实机长跑 → 排查 → 修复 → 热重启",
        "role": "智能体直接在沙箱内启动、监控与关闭自动机脚本，无需人肉守在电脑前反复重开，持续自循环打磨出 10,604 米 / 2,071 金币纪录。",
        "io": "拉起模拟器后台抓屏与实时跑酷链路。",
    },
}

ARCH_TRACE_STEPS = [
    {"visited": [], "cur": "LAUNCH", "edge": None, "caption": "第 1 步：AI 智能体在沙箱内自动启动跑酷脚本，开启无人值守长跑。"},
    {"visited": ["LAUNCH"], "cur": "MUMU", "edge": {"src": "LAUNCH", "dst": "MUMU"}, "caption": "第 2 步：调用 MuMu 模拟器底层接口后台抓屏（约 52 FPS），切后台干别的事也能自动跑。"},
    {"visited": ["LAUNCH", "MUMU"], "cur": "YOLO", "edge": {"src": "MUMU", "dst": "YOLO"}, "caption": "第 3 步：唯一神经网络 YOLO26n 用 2.0 ms 框出 16 类目标与熊大三态。"},
    {"visited": ["LAUNCH", "MUMU", "YOLO"], "cur": "GEO", "edge": {"src": "MUMU", "dst": "GEO"}, "caption": "第 4 步：根据木板接缝与护栏推算左中右三条跑道，并靠画面色调区分森林/峡谷/浅海。"},
    {"visited": ["LAUNCH", "MUMU", "YOLO", "GEO"], "cur": "FSM", "edge": {"src": "YOLO", "dst": "FSM"}, "caption": "第 5 步：五级状态机 0.1 ms 内按「保命 > 道具 > 预判 > 吃币」拍板。"},
    {"visited": ["LAUNCH", "MUMU", "YOLO", "GEO", "FSM"], "cur": "ADB", "edge": {"src": "FSM", "dst": "ADB"}, "caption": "第 6 步：常驻触控管道下发滑动或四连藤蔓长按，全链路约 26 ms。"},
    {"visited": ["LAUNCH", "MUMU", "YOLO", "GEO", "FSM", "ADB"], "cur": "BBOX", "edge": {"src": "FSM", "dst": "BBOX"}, "caption": "第 7 步：实机一旦撞车，黑匣子自动存下死前 140 帧与完整决策日志。"},
    {"visited": ["LAUNCH", "MUMU", "YOLO", "GEO", "FSM", "ADB", "BBOX"], "cur": "AGENT", "edge": {"src": "BBOX", "dst": "AGENT"}, "caption": "第 8 步：AI 智能体按闹钟自动醒来，看死前截图改逻辑、补 21 项单测并通知沙箱热重启！"},
]

HITL_NODES_DATA = {
    "S1": {
        "title": "路线一（传统老路）：纯手工冷启动",
        "metric": "适合新手 / 求稳打底",
        "desc": "从零开始纯手工一帧帧标注约 200 帧核心障碍（木障、挖掘机、滚木、土坑等）。路子最稳，但全靠人肉画框耗时费力，通常是新手或求稳时的保底做法。",
    },
    "S2": {
        "title": "路线二（推荐 · 智能预标）：多模态大模型预筛与初标",
        "metric": "强烈推荐 · 省力提效",
        "desc": "更聪明的起手路线：直接把原始截图交给多模态理解能力强的模型，先筛掉废帧、挑出高质量画面并自动生成初版标注框，彻底告别从零手画，人工只需把关精修。",
    },
    "S3": {
        "title": "3. 人工审核与精修",
        "metric": "确立标准样本",
        "desc": "人工快速核对初标，修齐紧贴轮廓、补全侧面旋转金币与熊大跑/跳/滚三态，并删掉撞倒大笑等干扰废帧。",
    },
    "S4": {
        "title": "4. 本地小模型批标 + 人工复核",
        "metric": "省去 80% 重复画框",
        "desc": "把人工精修好的标准样本喂给本地小模型，自动批量预标剩余几百帧素材，人工只需抽检复核是否吻合心意，再将高置信样本并入训练集。",
    },
    "S6": {
        "title": "5. 渐进微调（v1 → v6）",
        "metric": "704 帧 16 类 · mAP 92.6%",
        "desc": "数据不是一蹴而就，而是从两百余帧滚动扩充到 704 帧、6 个版本持续微调，最终达到 92.6% 平均精度与 2.0 ms 推理速度。",
    },
    "S7": {
        "title": "6. 实机长跑捕获新场景新道具",
        "metric": "持续发现盲区",
        "desc": "模型跑得越远，越会撞见阳光沙滩、跨道巨石、新道具和弯曲林荫道；新画面自动回流进下一轮多模态初筛与增量微调。",
    },
}

DECISION_SCENARIOS = [
    {
        "id": "boost_excavator",
        "label": "01 海滩老虎接挖掘机连环避让",
        "tier": "第四级 · 远距提前换道",
        "action": "提前右切连换两道（左道 → 右道）",
        "img": "assets/run_7180_combo_ar.webp",
        "visited": ["IN", "T0", "T1", "T15", "T2"],
        "cur": "T2_ACT",
        "edge": {"src": "T2", "dst": "T2_ACT"},
        "scene": "7,180 米海滩木栈道：刚从左道错开右侧老虎，正前方一二道又迎面冲来宽体挖掘机。",
        "naive": "如果只按单个中心点映射障碍，容易把占住两道的宽体挖掘机误算成只挡一条道；且加速俯冲若被当成翻滚锁死换道，就会来不及连续右切两道。",
        "ours": "采用边缘侵占跨道判定 + 1 秒翻滚动作时间窗校验：确认宽体挖掘机横压一二道后立刻触发连续右移，从右道安全缝隙稳健穿行。",
    },
    {
        "id": "river_mushroom",
        "label": "02 河边大蘑菇与金币陷阱",
        "tier": "第三级 · 战略道具保护",
        "action": "稳住左道不偏航（必踩大蘑菇）",
        "img": "assets/case_river_mushroom.webp",
        "visited": ["IN", "T0", "T1", "T15"],
        "cur": "T15_ACT",
        "edge": {"src": "T15", "dst": "T15_ACT"},
        "scene": "前方是跳不过去的深河，左道近处是必踩的弹跳大蘑菇，关卡故意在旁边中道放了一串诱饵金币。",
        "naive": "如果在道具层发现角色已在蘑菇道上就直接放行给后面的吃币层，低优先级的旁道金币就会在最后一刻把角色拉偏，直接坠河。",
        "ours": "在第三级设置「蘑菇近距护道锁」：只要当前车道近处有大蘑菇，直接锁定保持当前车道并屏蔽吃币层，确保稳稳弹跃深河。",
    },
    {
        "id": "jump_corridor_coin",
        "label": "03 障碍群前保命优先兼收金币",
        "tier": "第五级 · 安全走廊吃币",
        "action": "避险优先，顺路收入整串金币",
        "img": "assets/run_5156_coin_ar.webp",
        "visited": ["IN", "T0", "T1", "T15", "T2", "T4"],
        "cur": "T4_ACT",
        "edge": {"src": "T4", "dst": "T4_ACT"},
        "scene": "5,156 米海滩段：前方三道分布着老虎与木箱，中道与右道排着一长串闪亮金币。",
        "naive": "若把吃币权重抬得过高，程序极易冲进前方死胡同；反之若一刀切禁止吃币，又会白白错过安全通道里的成串金币。",
        "ours": "吃币永远处于最低优先级：必须先确认目标道在安全距离内无致死障碍，再优先选择金币更密的安全道，避障与收币兼得。",
    },
    {
        "id": "tiger_mount",
        "label": "04 吃到老虎蛋稳居中道",
        "tier": "第一级 · 特殊状态保护锁",
        "action": "开启 2.2 秒无敌稳态巡航",
        "img": "assets/run_tiger_egg_ar.webp",
        "visited": ["IN", "T0"],
        "cur": "T0_LOCK",
        "edge": {"src": "T0", "dst": "T0_LOCK"},
        "scene": "熊大在中道捡起老虎蛋，瞬间变身骑虎冲锋状态，一路可直接撞飞路障。",
        "naive": "变身瞬间脚下会多出一只老虎模型，如果缺乏状态记忆，检测器很容易把它误判成迎面扑来的野虎，导致角色吃完道具反而左右乱闪。",
        "ours": "记录拾取老虎蛋的时间戳，自动激活 2.2 秒无敌保护锁并忽略脚下坐骑框，让角色稳居中道一路清场。",
    },
    {
        "id": "canyon_vine",
        "label": "05 峡谷藤蔓四连穿环过崖",
        "tier": "第一级 · 峡谷四段序列摆荡",
        "action": "四连精确序列（925 / 578 / 868 / 780 ms）",
        "img": "assets/run_4399_vine_clean_ar.webp",
        "visited": ["IN", "T0"],
        "cur": "T0_VINE",
        "edge": {"src": "T0", "dst": "T0_VINE"},
        "scene": "跑出森林踏入无路可走的悬崖深谷，必须连续抓 4 根藤蔓穿金币环荡到对岸石拱门。",
        "naive": "深谷里没有三条跑道也没有常规路障，固定短脉宽容易擦墙落地，且第 4 根藤靠近对岸绿坡时画面色域变化易短暂切出峡谷状态。",
        "ours": "颜色特征识别进入峡谷后自动回放实机校准的 4 根藤蔓按压与间隔序列，并在第 4 根藤前加入 1.35 秒状态桥接，稳穿前 3 个金币环落回对岸拱门。",
    },
]

DECISION_NODES_DATA = {
    "IN": {"title": "感知融合输入", "detail": "汇总 16 类目标框、三条跑道边界与当前地形，筛除身后的过期框，算出每条道离最近危险的距离。"},
    "T0": {"title": "第一级 · 特殊场景接管", "detail": "优先处理脱离普通三道跑酷规律的状态：峡谷藤蔓、骑虎无敌、大蘑菇高空飞跃。"},
    "T0_VINE": {"title": "四连藤蔓精确摆荡", "detail": "回放实机校准的 4 段长按与松手序列（925/578/868/780 ms）加对岸石拱门桥接，稳定穿过前 3 个金币环并平稳着陆。"},
    "T0_LOCK": {"title": "坐骑与腾空保护锁", "detail": "吃老虎蛋后 2.2 秒禁乱换道；踩蘑菇升空防止树叶挡视野时乱滑，看到熊大落地奔跑立即提前解锁。"},
    "T1": {"title": "第二级 · 贴脸保命避障", "detail": "判断当前跑道是否马上要撞墙、撞挖掘机、撞跨道巨石，或已到达起跳与翻滚触发点。"},
    "T1_ACT": {"title": "立即避险动作", "detail": "优先切向安全邻道；从左道跨到右道前先检查中道是否挡路，土坑起跳时机经人工数据校准杜绝早跳。"},
    "T15": {"title": "第三级 · 战略道具抢吃", "detail": "按保命收益排序：断崖滑翔翼 > 全屏变金币宝箱 > 无敌老虎蛋 > 高跳大蘑菇，仅在路径安全时去吃。"},
    "T15_ACT": {"title": "安全切道与蘑菇护道", "detail": "已对准近距大蘑菇时直接锁道，防止被旁道诱饵金币勾走而掉进深河。"},
    "T2": {"title": "第四级 · 远距提前换道", "detail": "在挖掘机和扑面野虎还离得较远时就提前避开，留出充裕反应时间。"},
    "T2_ACT": {"title": "同等安全优先吃币道", "detail": "当左右两边一样安全时，不再机械固定往左躲，而是自动挑选金币更多的一侧。"},
    "T4": {"title": "第五级 · 安全走廊吃币", "detail": "最低优先级收益层：只要目标道没有致死障碍，主动对齐整串金币。"},
    "T4_ACT": {"title": "边避障边连吃金币", "detail": "在保命优先级不变的前提下，实现单局最高 2,071 枚金币的顺路收益。"},
    "STAY": {"title": "保持当前车道", "detail": "脚下安全且没有更划算的选择，减少多余滑动，让画面与定位更稳。"},
}


CRASH_CASES = [
    {
        "no": "01",
        "short": "老虎接挖掘机连环夹击",
        "tag": "深侧侵占与防误锁",
        "title": "7,180 米躲过中右道老虎后，宽体挖掘机横压一二道未能及时双右切",
        "img": "assets/run_7180_combo_ar.webp",
        "cap": "7,180 米海滩实机留影 · 刚避开右侧老虎（0.82），前方一二道迎面冲来大型挖掘机（0.89）",
        "what": "接连几局倒在同一类连环组合上：熊大先切入左道避开老虎，随后迎面冲来的宽体挖掘机横跨一二两道，旧版没及时连续右滑两道而撞上。",
        "why": "一方面按中心点算车道容易把深侵左道的挖掘机误标为单占中道；另一方面加速俯冲偶发误判翻滚态，也会锁死提前换道。",
        "fix": "新增挖掘机深侧侵占阈值与翻滚时间窗校验（仅在下滑指令后 1 秒内生效），一二道同时受阻时果断触发连续右移。",
        "result": "已写入 21 项回归测试，老虎与宽体挖掘机连环组合稳定提前切道避险。",
    },
    {
        "no": "02",
        "short": "河边蘑菇被金币勾偏",
        "tag": "优先级冲突",
        "title": "深河断崖前贪吃旁道诱饵金币，错失必踩大蘑菇坠河",
        "img": "assets/case_river_mushroom.webp",
        "cap": "崩前实机留影 · 左道近处大蘑菇 vs 中道诱饵金币串，前方为不可跨越深河",
        "what": "前方是一条跳不过去的宽河，熊大原本已经正对左道的大蘑菇，却在最后一刻突然往中道滑了一下，直接坠河结束。",
        "why": "旧逻辑发现熊大已经站在蘑菇道上时，没有明确「保持不动」，而是把控制权交给了后面的吃币层，结果低优先级的金币把熊大拉偏了。",
        "fix": "在第三级道具层新增「蘑菇护道」规则：只要当前道近处有大蘑菇，直接锁定当前车道，屏蔽后面的吃币动作。",
        "result": "已写入回归测试，河边大蘑菇场景不再被旁道金币诱拐。",
    },
    {
        "no": "03",
        "short": "沙滩蓝护栏与跨道巨石",
        "tag": "跨地形适配",
        "title": "进入阳光沙滩后跑道定位跳变，4,467 米遭遇跨两道巨石触发双左移",
        "img": "assets/run_4467_boulder_ar.webp",
        "cap": "4,467 米海滩实机留影 · 青蓝色木栈道侧护栏 + 占满两道宽度的巨石（0.90），顶栏果断执行 L2→0 双左移",
        "what": "跑出森林进入海滩后，贴边奔跑时偶尔分不清左右道；遇到占画面 40% 宽度的海滩巨石时，旧版以为它只挡了一条道而侧撞上去。",
        "why": "原来的赛道标定只认森林里的木板缝，没考虑海滩特有的青蓝色护栏；同时用单个中心点映射障碍，把超宽巨石只算在了 1 条道上。",
        "fix": "补充海滩青蓝护栏颜色识别来辅助定道；凡是宽度超过画面 30% 的巨石或挖掘机，按左右边缘同时占满受侵占的两条道。",
        "result": "修补后巨石场景直接触发双换道脱险，一路跑穿海滩并在 8,613 米自主闯入浅海关卡。",
    },
    {
        "no": "04",
        "short": "边道透视偏差与破万米",
        "tag": "透视校准",
        "title": "三道视角下二道木箱被误判到一道，校准边道透视宽后冲破 10,375 米",
        "img": "assets/run_10375_ar.webp",
        "cap": "10,354 米实机破万留影 · 透视青线严丝合缝贴齐木板接缝，稳健错身大型挖掘机",
        "what": "在三道躲开二道大木箱后，偶尔看到远处三道老虎却莫名左滑撞回二道木箱；此外高空吊桥无木板接缝时旧赛道线易残留。",
        "why": "熊大在三道时，旁边二道的透视底边宽度推算偏窄，左青线斜穿二道木箱把它误判到了一道，算法以为二道是空的。",
        "fix": "把边道透视宽度从 0.40 校准到 0.52–0.62 贴齐真实木板缝，并把刚避让车道的防回跳窗拉长至 1.05 秒。",
        "result": "修补后三道看二道木箱 100% 定位准确，紧接着跑出 10,375 米 · 1,543 金币破万米新纪录。",
    },
    {
        "no": "05",
        "short": "峡谷藤蔓四连穿环着陆",
        "tag": "序列校准",
        "title": "记录人工长按与松手节奏，四连摆荡稳定穿前 3 金币环落回石拱门",
        "img": "assets/run_4399_vine_clean_ar.webp",
        "cap": "4,411 米峡谷着陆留影 · 4 根藤蔓精确序列回放 + 对岸石拱门状态桥接",
        "what": "早期固定短脉宽虽能过崖但容易擦着对岸山壁落地；且第 4 根藤靠近对岸绿崖时场景识别短暂掉出峡谷态，漏掉最后一荡。",
        "why": "第 1 根藤需要长蓄力（约 925ms）才能拉高弧线穿环，而第 4 根藤前对岸草坡入镜导致颜色分类短暂切为未知态。",
        "fix": "新增鼠标长按节拍记录器锁定 4 根藤的精准按压与间隔序列，并在 1.35 秒内桥接未知态完成最后一荡。",
        "result": "连续多局稳定 100% 吃满前三个金币环并稳稳落回对岸石拱门继续冲刺。",
    },
]


GALLERY_ITEMS = [
    {
        "id": "split10375",
        "kind": "split",
        "mile": "10,375 m",
        "short": "双屏破万实录",
        "badge": "破万米双屏对照",
        "title": "10,375 米 · 1,543 金币：左侧原生画面，右侧实时感知与决策",
        "desc": "左边是模拟器原始奔跑画面，右上角破万里程与金币 100% 清晰无遮挡；右边同步叠出 YOLO26n 识别框、严丝合缝的青色透视三道线与顶栏动作状态，每一帧看见了什么、为什么这么走一目了然。",
        "leftImg": "assets/run_10375_raw.webp",
        "rightImg": "assets/run_10375_ar.webp",
        "thumb": "assets/run_10375_ar.webp",
        "highlights": [
            "后台显存直读 52.7 帧/秒，模拟器放到后台也不影响识别",
            "状态栏外置在游戏画面上方，右上角破万分数 100% 无遮挡",
            "单局连续 81 次有效避障与道具决策，最终创下 10,375 米纪录",
        ],
    },
    {
        "id": "g8613",
        "kind": "single",
        "mile": "8,613 m",
        "short": "浅海关卡突破",
        "badge": "跨地形泛化",
        "title": "浅海素材尚未入库训练，自主冲进 8,613 米海洋赛道",
        "desc": "浅海关卡此前仅采了少量原始截帧、尚未纳入 704 帧训练集中。得益于把「认物体」与「定跑道」做了解耦，即便脚下从木栈道变成蓝色海浪，依然自动识别 ocean 场景并推进至 8,613 米 / 1,010 金币。",
        "primary": "assets/run_8613_ocean_raw.webp",
        "alt": "assets/run_8613_ocean_ar.webp",
        "primaryLbl": "实机原图",
        "altLbl": "感知叠加",
        "thumb": "assets/run_8613_ocean_raw.webp",
    },
    {
        "id": "g7619",
        "kind": "single",
        "mile": "7,619 m",
        "short": "弯道林荫新图",
        "badge": "远端地形解锁",
        "title": "7,619 米 · 1,422 金币，稳定穿越首次解锁的弯曲森林跑道",
        "desc": "长跑突破 7,500 米后进入曲率明显变化的林荫弯道，透视标定与目标检测依然稳定锁定路障与沿弯道排布的金币串，稳步迈向万米大关。",
        "primary": "assets/run_7619_curve_raw.webp",
        "alt": "assets/run_7619_curve_ar.webp",
        "primaryLbl": "实机原图",
        "altLbl": "感知叠加",
        "thumb": "assets/run_7619_curve_raw.webp",
    },
    {
        "id": "g6748",
        "kind": "single",
        "mile": "6,748 m",
        "short": "海滩蓝护栏实战",
        "badge": "地形适配",
        "title": "精准适配海滩青蓝护栏，应对「二道老虎 + 挖掘机」复合模板",
        "desc": "针对阳光沙滩高亮度木栈道补充青蓝护栏辅助定道，并修复大型挖掘机跨道侵入判定，稳定通过高频复合关卡模板。",
        "primary": "assets/run_6748_beach_ar.webp",
        "alt": "assets/run_6748_beach_raw.webp",
        "primaryLbl": "感知叠加",
        "altLbl": "实机原图",
        "thumb": "assets/run_6748_beach_ar.webp",
    },
    {
        "id": "g6002",
        "kind": "single",
        "mile": "6,002 m",
        "short": "三道精准贴线",
        "badge": "边道透视校准",
        "title": "6,002 米 · 1,141 金币，三道透视青线严丝合缝卡齐木板缝",
        "desc": "校准边道透视宽度后，熊大贴着右侧海滩蓝护栏飞奔时，左侧两条青线与真实木板接缝完全重合，彻底根治三道误判二道障碍的问题。",
        "primary": "assets/run_6002_beach_ar.webp",
        "alt": "assets/run_6002_beach_raw.webp",
        "primaryLbl": "感知叠加",
        "altLbl": "实机原图",
        "thumb": "assets/run_6002_beach_ar.webp",
    },
    {
        "id": "g5573",
        "kind": "single",
        "mile": "7,180 m",
        "short": "海滩老虎挖掘机连环",
        "badge": "复杂组合避让",
        "title": "7,180 米海滩木栈道，老虎与宽体挖掘机同屏精准定位",
        "desc": "将 38px 监控栏外置于画面顶部，完整保留右上角里程与金币数字，同屏呈现老虎（0.82）、挖掘机（0.89）与青色透视赛道线。",
        "primary": "assets/run_7180_combo_ar.webp",
        "alt": "assets/run_7180_combo_raw.webp",
        "primaryLbl": "感知叠加",
        "altLbl": "实机原图",
        "thumb": "assets/run_7180_combo_ar.webp",
    },
    {
        "id": "g4467",
        "kind": "single",
        "mile": "4,467 m",
        "short": "跨道巨石双左移",
        "badge": "宽障碍跨道判定",
        "title": "4,467 米 · 1,161 币，识别跨两道海滩巨石果断执行双左移",
        "desc": "顶部实时状态栏清晰记录 L2→0 双左移决策，跨道宽度判定把超大圆石同时映射到中右两道，瞬间脱险并保持高金币收益。",
        "primary": "assets/run_4467_boulder_ar.webp",
        "alt": "assets/run_4467_boulder_raw.webp",
        "primaryLbl": "感知叠加",
        "altLbl": "实机原图",
        "thumb": "assets/run_4467_boulder_ar.webp",
    },
    {
        "id": "g4411",
        "kind": "single",
        "mile": "4,411 m",
        "short": "峡谷藤蔓通关",
        "badge": "四连穿环着陆",
        "title": "记录人工黄金节拍，四连摆荡稳稳落回对岸石拱门",
        "desc": "采用 4 根藤蔓精确序列（925 / 578 / 868 / 780 ms）搭配对岸石拱门状态桥接，实机稳定吃满前 3 个金币环并平稳落回跑道。",
        "primary": "assets/run_4411_vine_raw.webp",
        "alt": "assets/run_4411_vine_ar.webp",
        "primaryLbl": "实机原图",
        "altLbl": "感知叠加",
        "thumb": "assets/run_4411_vine_raw.webp",
    },
]

GT_SAMPLES = [
    {"img": "assets/gt_bear_air.webp", "label": "腾空姿态", "note": "双手举起且影子分离"},
    {"img": "assets/gt_bear_roll.webp", "label": "翻滚姿态", "note": "缩成一团钻过横栏"},
    {"img": "assets/gt_glider.webp", "label": "滑翔翼", "note": "断崖必吃最高优道具"},
    {"img": "assets/gt_chest.webp", "label": "宝箱道具", "note": "前方障碍全变金币"},
    {"img": "assets/gt_tiger_egg.webp", "label": "老虎蛋", "note": "变身坐骑无敌冲锋"},
    {"img": "assets/gt_gopher_pit.webp", "label": "地面土坑", "note": "实机校准起跳时机"},
]


SLIDE_META = [
    {"id": "p01", "group": "问题与成果", "label": "熊大快跑 · YOLO 与状态机控制", "tag": "概览"},
    {"id": "p02", "group": "路线对照", "label": "三条常见路线，各自卡在哪道边界？", "tag": "路线对照"},
    {"id": "p02b", "group": "路线对照", "label": "为什么放弃端到端强化学习？", "tag": "选型取舍"},
    {"id": "p03", "group": "系统链路", "label": "实机运行与智能体排查循环", "tag": "运行循环"},
    {"id": "p04", "group": "数据与评测", "label": "从 200 帧到 704 帧：标注与评测", "tag": "标注评测"},
    {"id": "p05", "group": "决策逻辑", "label": "复杂局面如何拍板：五级状态机", "tag": "状态机"},
    {"id": "p08", "group": "边界与开源", "label": "在 10,604 米处停下：局限与开源", "tag": "边界开源"},
]

ROUTE_MODALS = {
    "template": {
        "colIdx": 1,
        "badge": "路线 01 · 传统 CV 工程流",
        "title": "模板匹配 + 有限状态机（FSM）",
        "rep": "典型代表：MAA / MaaFramework 生态（MaaDebugger + Pipeline 编辑器）、原神 BetterGI",
        "img": "assets/route_template_fsm.webp",
        "cap": "左：MaaDebugger 实机调试视图（右上角绿框为 ROI 裁剪区、红框为 TemplateMatch 命中坐标与分数）；右：MaaPipelineEditor 可视化状态机节点编排",
        "how": "预先截取固定大小与位置的图标模板，在实时截图中逐像素滑窗计算相似度（复杂目标辅以轻量检测/OCR），定位后驱动状态机按既定流程点击或按键。",
        "fit": "在固定 UI、日常刷图、大世界定时采集等场景中极其稳定：白盒可控、维护简单、不侵入游戏内存。",
        "gap": "纯模板匹配一旦进入高速 3D 跑酷，障碍持续近大远小缩放、金币高速旋转、地形剧烈切换就会迅速失效。我们继承了它的「状态机可控性」，并用单一轻量 YOLO 接管 3D 视觉感知。",
    },
    "cnn": {
        "colIdx": 2,
        "badge": "路线 02 · 行为克隆监督流",
        "title": "整图模式识别（CNN 端到端按键分类）",
        "rep": "典型代表：B 站 2024 海绵宝宝版《地铁跑酷》启蒙原型（importMeaning）",
        "img": "assets/route_cnn_subway.webp",
        "cap": "启蒙原型实景：直接将整张游戏画面分为「跳跃(W) / 翻滚(S) / 左移(A) / 右移(D)」四类按键标签",
        "how": "人工先试玩采集大量「整张画面 → 当前按键」样本，直接训练图像分类网络（如 ResNet / MobileNet），推理时输入整帧画面并输出最高概率的按键。",
        "fit": "原型搭建极快，在单一背景、规则简单的固定赛道上可以迅速跑出可演示的效果。",
        "gap": "本质是按整图纹理做“刷题匹配”：一旦地形底色切换（森林→海滩→浅海）或出现复合障碍（河边蘑菇+旁道诱饵金币），分布漂移会导致误操作；且撞车后难以判断是没认出障碍还是算错车道。",
    },
    "rl": {
        "colIdx": 3,
        "badge": "路线 03 · 端到端强化学习流",
        "title": "端到端强化学习（PPO / DQN）",
        "rep": "典型代表：Super Mario Bros.（gym-super-mario-bros + PPO / DQN）、Atari DQN",
        "img": "assets/route_rl_mario.webp",
        "cap": "左上：NES 马里奥开源模拟器环境；左下：PyTorch 4×84×84 灰度帧堆叠像素张量输入；右：Stable-Baselines3 PPO 在 1-1 关卡实测需 1,000 万步（1e7）剧烈震荡才趋于稳定",
        "how": "不写人工避障规则，直接将连续 4 帧 84×84 灰度画面输入策略网络，依靠开源模拟器多开百倍加速进行千万步交互试错，通过通关加分与死亡惩罚反向更新权重。",
        "fit": "在开源或可控模拟器（NES / Atari / MuJoCo 自建环境）中上限极高——可关闭渲染百倍加速、多进程并发，并直接读取游戏内存坐标与精确奖励。",
        "gap": "面对闭源商业安卓手游，帧率锁死在实机 25 FPS 且重开耗时数秒；单看右侧 2D 马里奥 1-1 就需一千万步，更别提 4,000 米峡谷藤蔓与 8,000 米浅海这类稀疏关卡。",
    },
}


def sanitize_svg(svg_text: str) -> str:
    """Fix repeated `sans-sans-sans-serif` caused by `\bserif\b` matching hyphenated `sans-serif`."""
    return re.sub(r"(?:sans-)+serif", "sans-serif", svg_text, flags=re.I)


def build_gt_grid_html() -> str:
    items = []
    for s in GT_SAMPLES:
        items.append(f"""
        <figure class="gt-item" data-zoom-src="{s['img']}" data-zoom-cap="{s['label']} · {s['note']}">
          <img src="{s['img']}" alt="{s['label']}" loading="lazy" />
          <figcaption><b>{s['label']}</b><span>{s['note']}</span></figcaption>
        </figure>
        """)
    return "\n".join(items)


def build_p06_rail_html() -> str:
    btns = []
    for i, c in enumerate(CRASH_CASES):
        btns.append(f"""
        <button type="button" class="case-rail-btn{' on' if i == 0 else ''}" data-cidx="{i}">
          <span class="cr-no">{c['no']}</span>
          <span class="cr-main">
            <b>{c['short']}</b>
            <em>{c['tag']}</em>
          </span>
        </button>
        """)
    return "\n".join(btns)


def build_p07_strip_html() -> str:
    btns = []
    for i, g in enumerate(GALLERY_ITEMS):
        btns.append(f"""
        <button type="button" class="film-btn{' on' if i == 0 else ''}" data-gidx="{i}">
          <img src="{g['thumb']}" alt="{g['short']}" loading="lazy" />
          <span class="fb-meta">
            <b>{g['mile']}</b>
            <em>{g['short']}</em>
          </span>
        </button>
        """)
    return "\n".join(btns)


def main() -> None:
    print("[1/3] Prerendering 3 landscape Mermaid 13 SVGs...")
    raw_svgs = render_mermaid_batch(MERMAID_DIAGRAMS)
    svgs = {k: sanitize_svg(v) for k, v in raw_svgs.items()}

    mermaid_js = (SHARED_DIR / "mermaid_interact.js").read_text(encoding="utf-8")
    picker_js = (SHARED_DIR / "case_picker.js").read_text(encoding="utf-8")

    gt_grid_html = build_gt_grid_html()
    p06_rail_html = build_p06_rail_html()
    p07_strip_html = build_p07_strip_html()

    scenario_tabs_html = "\n".join(
        f'<button type="button" class="u-tab{" on" if i == 0 else ""}" data-sc="{sc["id"]}">{sc["label"]}</button>'
        for i, sc in enumerate(DECISION_SCENARIOS)
    )

    data_payload = json.dumps(
        {
            "slides": SLIDE_META,
            "routeModals": ROUTE_MODALS,
            "archNodes": ARCH_NODES_DATA,
            "archTrace": ARCH_TRACE_STEPS,
            "hitlNodes": HITL_NODES_DATA,
            "decisionScenarios": DECISION_SCENARIOS,
            "decisionNodes": DECISION_NODES_DATA,
        },
        ensure_ascii=False,
    )

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>熊大快跑 · 基于 YOLO 与状态机的跑酷控制</title>
<style>
:root {{
  --sans: 'PingFang SC', 'Noto Sans SC', 'MiSans', 'Microsoft YaHei UI', 'Microsoft YaHei', system-ui, -apple-system, sans-serif;
  --mono: 'Cascadia Mono', 'JetBrains Mono', 'SFMono-Regular', Consolas, 'PingFang SC', 'Microsoft YaHei UI', sans-serif;

  /* Unified Warm Archival Shell */
  --paper: #f7f6f2;
  --pure: #ffffff;
  --khaki: #f3ebd8;
  --khaki-deep: #e8dcc0;
  --ink: #181a1f;
  --text: #2f343d;
  --sub: #606670;
  --rule: #d9d5ca;
  --rule2: #b9b5a8;
  --pine: #1f6f54;
  --pine-bg: rgba(31, 111, 84, .09);
  --amber: #b86b24;
  --amber-bg: rgba(184, 107, 36, .10);
  --brick: #c2410c;
  --brick-bg: rgba(194, 65, 12, .08);

  /* Crisp Cold-White Swiss Drafting Grid (Harmonized with Deck Pine / Khaki / Brick Palette!) */
  --draft-bg: #fafafa;
  --draft-card: #ffffff;
  --draft-ink: #141619;
  --draft-rule: #d4d4d4;
  --accent: #1f6f54;
  --accent-bg: #eef6f2;
  --orange: #1f6f54;
  --orange-bg: #eef6f2;
  --trace-out: #c2410c;
  --trace-out-bg: #fdf2ef;
  --blue: #1d4ed8;
  --blue-bg: #eff4ff;
  --green: #1f6f54;
  --green-bg: #eef6f2;

  --ctrl-h: 34px;
}}

* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{
  width: 100%; height: 100%; overflow: hidden;
  font-family: var(--sans);
  font-variant-numeric: tabular-nums;
  -webkit-font-smoothing: antialiased;
  background: var(--paper);
  color: var(--ink);
}}
button {{ font: inherit; color: inherit; }}
code, .mono {{ font-family: var(--mono); }}
[hidden] {{ display: none !important; }}

/* ==================== FULL-BLEED WIDESCREEN STAGE ==================== */
.deck-stage {{
  width: 100vw; height: 100vh;
  display: flex; flex-direction: column;
  background: var(--paper);
  overflow: hidden;
}}

/* ==================== UNIFIED CALM TOP BAR (50px, ZERO SKIN FLASH) ==================== */
.deck-topbar {{
  height: 50px; flex-shrink: 0;
  padding: 0 clamp(18px, 2.2vw, 34px);
  background: var(--pure);
  border-bottom: 1.5px solid var(--ink);
  display: flex; align-items: center; justify-content: space-between; gap: 16px;
  position: relative; z-index: 60;
}}
.tb-brand {{ display: flex; align-items: center; gap: 12px; min-width: 0; }}
.tb-badge {{
  font-family: var(--mono); font-size: 12px; font-weight: 800; letter-spacing: .04em;
  padding: 3px 9px; border: 1.4px solid var(--ink); border-radius: 2px;
  background: var(--khaki); color: var(--ink); box-shadow: 2px 2px 0 var(--ink);
  flex-shrink: 0;
}}
.tb-title {{
  font-size: clamp(14px, 1.05vw, 17px); font-weight: 700; white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis;
}}
.tb-progress {{ display: flex; align-items: center; gap: 7px; }}
.prog-dot {{
  width: 22px; height: 6px; border-radius: 2px;
  border: 1px solid var(--ink); background: transparent;
  cursor: pointer; transition: all .16s ease;
}}
.prog-dot:hover {{ background: var(--khaki); }}
.prog-dot.on {{ width: 40px; background: var(--pine); border-color: var(--ink); }}

/* ==================== STAGGERED HOVER DIRECTORY (UNIFIED KHAKI) ==================== */
.case-picker {{ position: relative; display: inline-flex; align-items: center; flex-shrink: 0; }}
.cp-trigger {{
  display: inline-flex; align-items: center; gap: 8px; height: 34px;
  padding: 0 12px; border: 1.5px solid var(--ink); background: var(--khaki); border-radius: 3px;
  font-size: 13px; font-weight: 700; color: var(--ink); cursor: pointer;
  box-shadow: 2px 2px 0 var(--ink);
  transition: box-shadow .12s ease, background .12s ease;
}}
.cp-trigger:hover, .case-picker.is-open .cp-trigger {{
  background: var(--khaki-deep); box-shadow: 3px 3px 0 var(--ink);
}}
.cp-trigger .cp-bars {{ display: inline-flex; flex-direction: column; gap: 2.5px; width: 11px; }}
.cp-trigger .cp-bars i {{ display: block; height: 1.5px; background: var(--ink); }}
.cp-trigger .cp-cnt {{ font-family: var(--mono); font-size: 11.5px; color: var(--sub); }}
.cp-trigger .cp-txt {{ max-width: 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.cp-trigger .cp-caret {{ font-size: 10px; transition: transform .16s ease; }}
.case-picker.is-open .cp-trigger .cp-caret {{ transform: rotate(180deg); }}

.cp-menu {{
  position: absolute; top: calc(100% + 9px); right: 0;
  width: min(360px, calc(100vw - 28px)); max-height: calc(100vh - 76px);
  overflow-y: auto; overflow-x: hidden;
  display: flex; flex-direction: column; gap: 6px; padding: 9px 11px 11px;
  background: #f7f6f2;
  border: 1.5px dashed rgba(24, 26, 31, .35); border-radius: 3px;
  box-shadow: 0 10px 28px rgba(24, 26, 31, .12);
  z-index: 120; opacity: 0; visibility: hidden; pointer-events: none;
  transition: opacity .14s ease, visibility 0s linear .16s;
}}
.cp-menu:before {{ content: ""; position: absolute; left: -12px; right: -12px; top: -14px; height: 16px; }}
.case-picker.is-open .cp-menu {{
  opacity: 1; visibility: visible; pointer-events: auto;
  transition: opacity .14s ease, visibility 0s;
}}
.cp-grp {{
  display: flex; align-items: center; gap: 7px; padding: 3px 2px 1px;
  font-family: var(--mono); font-size: 11px; font-weight: 700; color: var(--sub);
  opacity: 0; transition: opacity .14s ease;
}}
.cp-grp:before {{ content: ""; width: 11px; height: 1.5px; background: var(--ink); }}
.case-picker.is-open .cp-grp {{
  opacity: 1;
  transition: opacity .16s ease calc(var(--i, 0) * 18ms);
}}
.cp-item {{
  width: 100%; text-align: left; cursor: pointer;
  display: grid; grid-template-columns: 26px 1fr auto; align-items: baseline; gap: 8px;
  padding: 8px 10px; background: var(--pure); border: 1.35px solid var(--ink); border-radius: 2px;
  box-shadow: 2.5px 2.5px 0 rgba(24, 26, 31, .14); color: var(--ink); font-size: 13px;
  opacity: 0; pointer-events: none;
  transition: opacity .14s ease, background .1s ease, box-shadow .1s ease, border-color .1s ease;
}}
.case-picker.is-open .cp-item {{
  opacity: 1; pointer-events: auto;
  transition: opacity .18s ease calc(var(--i, 0) * 20ms), background .1s ease, box-shadow .1s ease, border-color .1s ease;
}}
.case-picker.is-open .cp-item:hover {{ background: var(--paper); border-color: var(--pine); box-shadow: 3px 3px 0 var(--ink); }}
.cp-item.on {{ background: var(--khaki); font-weight: 700; box-shadow: 3px 3px 0 var(--ink); }}
.cp-item .cp-idx {{ font-family: var(--mono); font-size: 11px; font-weight: 700; color: var(--sub); }}
.cp-item.on .cp-idx {{ color: var(--ink); }}
.cp-item .cp-tag {{
  font-family: var(--mono); font-size: 10.5px; font-weight: 600; color: var(--sub);
  padding: 1px 6px; border: 1px solid var(--rule); border-radius: 2px; background: var(--paper);
}}
.cp-foot {{
  display: flex; justify-content: space-between; padding: 4px 2px 0;
  font-family: var(--mono); font-size: 11px; color: var(--sub);
  opacity: 0; transition: opacity .14s ease;
}}
.case-picker.is-open .cp-foot {{
  opacity: 1;
  transition: opacity .18s ease calc(var(--i, 0) * 18ms);
}}

/* ==================== SLIDES VIEWPORT ==================== */
.slides-viewport {{ position: relative; flex: 1; min-height: 0; overflow: hidden; }}
.slide {{
  position: absolute; inset: 0;
  padding: clamp(16px, 2.2vh, 28px) clamp(22px, 2.6vw, 40px) clamp(14px, 1.8vh, 22px);
  display: flex; flex-direction: column; gap: clamp(12px, 1.6vh, 18px);
  opacity: 0; visibility: hidden; pointer-events: none;
  transform: translateY(6px);
  transition: opacity .22s ease, transform .22s ease, visibility 0s linear .22s;
  background: var(--paper);
}}
.slide.active {{
  opacity: 1; visibility: visible; pointer-events: auto;
  transform: translateY(0);
  transition: opacity .22s ease, transform .22s ease, visibility 0s;
}}

/* Crisp Technical Drafting Stage for P03–P05 (inner canvas cold-white + signal orange, outer shell stays calm & unified!) */
.slide.stage-draft {{
  background: var(--draft-bg);
  background-image: linear-gradient(to right, rgba(17,17,17,.03) 1px, transparent 1px),
                    linear-gradient(to bottom, rgba(17,17,17,.03) 1px, transparent 1px);
  background-size: 32px 32px;
  padding: clamp(12px, 1.6vh, 20px) clamp(20px, 2.3vw, 34px) clamp(10px, 1.4vh, 16px);
  gap: clamp(10px, 1.2vh, 14px);
}}

/* Canvas Focus Mode (展宽画布): hides slide title & strips to maximize Mermaid SVG height while keeping right inspector! */
.slide.canvas-focus .slide-head,
.slide.canvas-focus .scen-strip {{ display: none !important; }}
.slide.canvas-focus {{ padding-top: 10px; }}

/* ==================== UNIFIED QUIET FOOTER (34px) ==================== */
.deck-footer {{
  height: 34px; flex-shrink: 0;
  padding: 0 clamp(18px, 2.2vw, 34px);
  background: var(--pure);
  border-top: 1.5px solid var(--ink);
  display: flex; align-items: center; justify-content: space-between;
  font-family: var(--mono); font-size: 11.5px; color: var(--sub);
}}
.foot-nav {{ display: inline-flex; align-items: center; gap: 10px; }}
.nav-btn {{
  height: 24px; padding: 0 11px; background: var(--paper);
  border: 1.2px solid var(--ink); border-radius: 2px;
  font-size: 11.5px; font-weight: 700; color: var(--ink); cursor: pointer;
  transition: background .12s;
}}
.nav-btn:hover:not(:disabled) {{ background: var(--khaki); }}
.nav-btn:disabled {{ opacity: .34; cursor: not-allowed; }}

/* ==================== TYPOGRAPHY & UNDERLINE TABS ==================== */
.slide-head {{
  display: flex; justify-content: space-between; align-items: flex-end; gap: 20px;
  padding-bottom: 9px; border-bottom: 1.8px solid var(--ink); flex-shrink: 0;
}}
.stage-draft .slide-head {{ border-bottom: 1.4px solid var(--draft-ink); padding-bottom: 8px; }}
.sh-lead {{ display: flex; align-items: baseline; gap: 12px; min-width: 0; }}
.sh-num {{
  font-family: var(--mono); font-size: clamp(12px, 0.85vw, 14px); font-weight: 800;
  color: var(--pine); flex-shrink: 0;
}}
.stage-draft .sh-num {{ color: var(--orange); }}
.slide-head h2 {{
  font-size: clamp(20px, 1.7vw, 28px); font-weight: 800; letter-spacing: -.02em;
  line-height: 1.2; white-space: nowrap;
}}
.slide-head .sh-sub {{
  font-size: clamp(12px, 0.86vw, 14.5px); color: var(--sub); text-align: right; line-height: 1.4;
}}

.u-tabs {{ display: inline-flex; align-items: center; gap: clamp(12px, 1.2vw, 20px); flex-wrap: wrap; }}
.u-tab {{
  background: none; border: 0; padding: 4px 1px 6px;
  font-size: clamp(12px, 0.86vw, 14px); font-weight: 600; color: var(--sub);
  cursor: pointer; position: relative; white-space: nowrap; transition: color .14s;
}}
.u-tab:hover {{ color: var(--ink); }}
.u-tab.on {{ color: var(--ink); font-weight: 800; }}
.u-tab:after {{
  content: ""; position: absolute; left: 0; right: 0; bottom: 0; height: 2.2px;
  background: var(--pine); transform: scaleX(0); transform-origin: left;
  transition: transform .18s cubic-bezier(.22, 1, .36, 1);
}}
.u-tab.on:after {{ transform: scaleX(1); }}
.stage-draft .u-tab.on {{ color: var(--orange); }}
.stage-draft .u-tab:after {{ background: var(--orange); }}

/* ==================== P01 COVER (DECLUTTERED · BREATHABLE) ==================== */
.cover-grid {{
  flex: 1; min-height: 0;
  display: grid; grid-template-columns: 1.45fr 0.65fr; gap: clamp(26px, 3vw, 52px); align-items: stretch;
}}
.cover-left {{
  display: flex; flex-direction: column; justify-content: center; gap: clamp(20px, 3vh, 34px);
  padding-right: clamp(4px, 1vw, 16px);
}}
.cover-tag {{
  display: inline-flex; align-items: center; gap: 10px;
  font-size: clamp(12.5px, 0.88vw, 15px); font-weight: 700; color: var(--pine);
}}
.cover-tag:before {{ content: ""; width: 26px; height: 2.5px; background: var(--pine); }}
.cover-title {{
  font-size: clamp(38px, 3.8vw, 66px); font-weight: 800; line-height: 1.12;
  letter-spacing: -.025em; color: var(--ink); margin-top: 10px;
}}
.cover-title em {{
  font-style: normal; color: var(--pine);
  border-bottom: 4px solid var(--khaki-deep); padding-bottom: 2px;
}}
.cover-desc {{
  font-size: clamp(14.5px, 1.12vw, 19.5px); line-height: 1.68; color: var(--text);
  max-width: 780px; margin-top: 14px;
}}
.kpi-quad {{
  display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: clamp(12px, 1.2vw, 18px);
  max-width: 760px;
}}
.kpi-card {{
  background: var(--pure); border: 1.5px solid var(--ink); border-radius: 3px;
  box-shadow: 3px 3px 0 var(--ink); padding: clamp(14px, 1.8vh, 22px) clamp(16px, 1.4vw, 24px);
  display: flex; flex-direction: column; gap: 4px;
}}
.kpi-card.k-pine {{ border-left: 5px solid var(--pine); }}
.kpi-card.k-amber {{ border-left: 5px solid var(--amber); }}
.kpi-val {{
  font-family: var(--mono); font-size: clamp(26px, 2.35vw, 40px); font-weight: 800;
  letter-spacing: -.02em; line-height: 1.1; color: var(--ink);
}}
.kpi-lbl {{ font-size: clamp(13px, 0.92vw, 16px); font-weight: 700; color: var(--text); }}
.kpi-sub {{ font-size: clamp(11.5px, 0.78vw, 13.5px); color: var(--sub); }}

.cover-right {{
  display: flex; flex-direction: column; gap: 10px;
  background: var(--pure); border: 1.6px solid var(--ink); border-radius: 3px;
  box-shadow: 4px 4px 0 var(--ink); padding: 12px 14px; min-height: 0;
}}
.specimen-head {{
  display: flex; justify-content: space-between; align-items: center; gap: 10px;
  border-bottom: 1px solid var(--rule); padding-bottom: 6px; flex-shrink: 0;
}}
.specimen-stage {{
  flex: 1; min-height: 0; background: #14161a; border: 1.4px solid var(--ink);
  display: flex; align-items: center; justify-content: center; overflow: hidden; cursor: zoom-in;
}}
.specimen-stage img {{ height: 100%; width: 100%; object-fit: contain; display: block; }}
.specimen-cap {{
  font-size: clamp(11.5px, 0.8vw, 14px); color: var(--text);
  display: flex; justify-content: space-between; align-items: baseline; gap: 10px; flex-shrink: 0;
}}
.specimen-cap b {{ color: var(--pine); font-weight: 700; white-space: nowrap; }}

/* ==================== P02 ROUTE COMPARISON ==================== */
.p02-grid {{
  flex: 1; min-height: 0;
  display: grid; grid-template-columns: 0.84fr 1.66fr; gap: clamp(14px, 1.6vw, 24px); align-items: stretch;
}}
.route-rail {{
  display: flex; flex-direction: column; gap: clamp(9px, 1.15vh, 14px); min-height: 0;
}}
.route-card {{
  flex: 1; min-height: 0; background: var(--pure); border: 1.5px solid var(--ink); border-radius: 3px;
  box-shadow: 3px 3px 0 var(--ink); padding: 9px 11px; cursor: pointer; text-align: left;
  display: grid; grid-template-columns: 44% 1fr; gap: 11px; align-items: center;
  transition: transform .14s, box-shadow .14s, background .14s;
}}
.route-card:hover, .route-card.is-hl {{
  background: var(--khaki); transform: translate(-1.5px, -1.5px); box-shadow: 4.5px 4.5px 0 var(--ink);
}}
.rc-thumb {{
  height: 100%; max-height: 118px; width: 100%; border: 1.25px solid var(--ink); border-radius: 2px;
  overflow: hidden; background: #0d0f12; display: flex; align-items: center; justify-content: center;
}}
.rc-thumb img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
.rc-body {{ display: flex; flex-direction: column; gap: 4px; min-width: 0; }}
.rc-top {{ display: flex; justify-content: space-between; align-items: center; gap: 6px; }}
.rc-kicker {{ font-family: var(--mono); font-size: 10.5px; font-weight: 700; color: var(--pine); }}
.rc-open {{
  font-size: 10.5px; font-weight: 700; color: var(--ink); padding: 1px 6px;
  background: var(--paper); border: 1px solid var(--ink); border-radius: 2px; white-space: nowrap;
}}
.route-card:hover .rc-open {{ background: var(--pure); color: var(--pine); border-color: var(--pine); }}
.rc-body h3 {{ font-size: clamp(13px, 0.96vw, 16px); font-weight: 800; color: var(--ink); line-height: 1.28; }}
.rc-body p {{ font-size: clamp(11px, 0.78vw, 13px); color: var(--text); line-height: 1.44; }}
.rc-rep {{ font-size: 10.8px; color: var(--sub); font-weight: 600; }}

.p02-right {{ display: flex; flex-direction: column; gap: clamp(12px, 1.5vh, 18px); min-height: 0; }}
.cmp-wrap {{
  flex: 1; display: flex; flex-direction: column;
  background: var(--pure); border: 1.5px solid var(--ink); border-radius: 3px;
  box-shadow: 3.5px 3.5px 0 var(--ink); overflow: hidden;
}}
.lc-table {{ width: 100%; height: 100%; border-collapse: collapse; font-size: clamp(11.5px, 0.82vw, 14.2px); }}
.lc-table th, .lc-table td {{
  padding: clamp(9px, 1.25vh, 16px) clamp(10px, 0.9vw, 14px);
  border-bottom: 1px solid var(--rule); text-align: left; vertical-align: middle; line-height: 1.48;
  transition: background .14s;
}}
.lc-table th {{ background: var(--khaki); border-bottom: 1.5px solid var(--ink); font-weight: 800; color: var(--ink); }}
.lc-table th[data-rcol] {{ cursor: pointer; }}
.lc-table th[data-rcol]:hover {{ background: var(--khaki-deep); }}
.lc-table th.col-ours {{ background: #dceee6; color: var(--pine); }}
.lc-table td.col-dim {{ font-weight: 700; color: var(--ink); width: 88px; white-space: nowrap; background: var(--paper); }}
.lc-table td.col-ours {{ background: rgba(31, 111, 84, .065); font-weight: 600; color: var(--ink); }}
.lc-table .col-hl {{ background: rgba(243, 235, 216, .72) !important; }}
.lc-table th.col-hl {{ background: #e8dcc0 !important; color: var(--brick) !important; }}
.lc-table tr:last-child td {{ border-bottom: 0; }}

.principle-band {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; flex-shrink: 0; }}
.princ-card {{
  background: var(--pure); border: 1.4px solid var(--ink); border-radius: 3px;
  padding: clamp(11px, 1.3vh, 16px) clamp(13px, 1.1vw, 18px); border-top: 4px solid var(--pine);
}}
.princ-card.b2 {{ border-top-color: var(--amber); }}
.princ-card.b3 {{ border-top-color: var(--brick); }}
.princ-card b {{ display: block; font-size: clamp(13px, 0.92vw, 15.5px); margin-bottom: 4px; color: var(--ink); }}
.princ-card p {{ font-size: clamp(11.5px, 0.8vw, 13.8px); color: var(--text); line-height: 1.5; }}

/* ==================== ROUTE DETAIL POPOVER MODAL ==================== */
.route-modal {{
  position: fixed; inset: 0; z-index: 180;
  background: rgba(24, 26, 31, .68); backdrop-filter: blur(4px);
  display: none; align-items: center; justify-content: center; padding: 28px;
}}
.route-modal.open {{ display: flex; }}
.rm-card {{
  width: min(1240px, 94vw); max-height: 90vh; overflow: hidden;
  background: var(--paper); border: 1.8px solid var(--ink); border-radius: 4px;
  box-shadow: 7px 7px 0 var(--ink); display: flex; flex-direction: column;
}}
.rm-head {{
  padding: 12px 18px; background: var(--khaki); border-bottom: 1.5px solid var(--ink);
  display: flex; justify-content: space-between; align-items: center; gap: 12px;
}}
.rm-head-l {{ display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }}
.rm-badge {{
  font-family: var(--mono); font-size: 11.5px; font-weight: 800; color: var(--pine);
  padding: 2px 8px; background: var(--pure); border: 1.2px solid var(--ink); border-radius: 2px;
}}
.rm-head h3 {{ font-size: 18px; font-weight: 800; color: var(--ink); }}
.rm-close {{
  padding: 4px 12px; background: var(--pure); border: 1.3px solid var(--ink); border-radius: 2px;
  font-size: 12.5px; font-weight: 700; cursor: pointer; color: var(--ink);
}}
.rm-close:hover {{ background: var(--ink); color: var(--pure); }}
.rm-body {{
  padding: 18px 20px; display: grid; grid-template-columns: minmax(0, 1.48fr) minmax(0, 0.92fr); gap: 20px; align-items: stretch;
}}
.rm-media {{ display: flex; flex-direction: column; gap: 8px; min-width: 0; }}
.rm-img-box {{
  position: relative; flex: 1; min-height: 360px; height: min(500px, 56vh); background: #14161a; border: 1.4px solid var(--ink);
  border-radius: 2px; overflow: hidden; display: flex; align-items: center; justify-content: center; cursor: zoom-in;
}}
.rm-img-box img {{ width: 100%; height: 100%; object-fit: contain; display: block; }}
.rm-cap {{ font-size: 12px; color: var(--sub); line-height: 1.45; }}
.rm-notes {{ display: flex; flex-direction: column; gap: 10px; justify-content: center; }}
.rm-rep {{ font-size: 12.5px; font-weight: 700; color: var(--pine); }}
.rm-box {{
  padding: 10px 12px; background: var(--pure); border: 1px solid var(--rule);
  border-left: 3.5px solid var(--ink); border-radius: 2px;
}}
.rm-box.b-fit {{ border-left-color: var(--amber); }}
.rm-box.b-gap {{ border-left-color: var(--pine); background: rgba(31, 111, 84, .055); }}
.rm-box b {{ display: block; font-size: 12.5px; color: var(--ink); margin-bottom: 3px; }}
.rm-box p {{ font-size: 13px; color: var(--text); line-height: 1.55; }}

/* ==================== P02B ENGINEERING PHILOSOPHY ==================== */
.phil-grid {{
  flex: 1; min-height: 0;
  display: grid; grid-template-columns: 1.12fr 0.88fr; gap: clamp(16px, 1.8vw, 28px); align-items: stretch;
}}
.phil-left, .phil-right {{
  display: flex; flex-direction: column; gap: clamp(10px, 1.3vh, 16px); min-height: 0;
}}
.thesis-banner {{
  background: var(--khaki); border: 1.6px solid var(--ink); border-left: 5px solid var(--pine);
  border-radius: 3px; box-shadow: 3.5px 3.5px 0 var(--ink);
  padding: clamp(12px, 1.5vh, 18px) clamp(15px, 1.4vw, 22px); flex-shrink: 0;
}}
.thesis-banner b {{ display: block; font-size: clamp(14px, 1.05vw, 18px); color: var(--ink); margin-bottom: 4px; }}
.thesis-banner p {{ font-size: clamp(12px, 0.86vw, 14.5px); color: var(--text); line-height: 1.58; }}
.phil-stack {{ flex: 1; display: flex; flex-direction: column; gap: clamp(10px, 1.2vh, 14px); min-height: 0; }}
.phil-card {{
  flex: 1; background: var(--pure); border: 1.45px solid var(--ink); border-radius: 3px;
  box-shadow: 3px 3px 0 var(--ink); padding: clamp(11px, 1.3vh, 16px) clamp(14px, 1.3vw, 20px);
  display: grid; grid-template-columns: 36px 1fr; gap: 12px; align-items: center;
}}
.phil-card.c-brick {{ border-left: 4.5px solid var(--brick); }}
.phil-card.c-pine {{ border-left: 4.5px solid var(--pine); }}
.phil-card.c-amber {{ border-left: 4.5px solid var(--amber); }}
.phil-idx {{
  font-family: var(--mono); font-size: clamp(17px, 1.3vw, 22px); font-weight: 800; color: var(--ink); line-height: 1;
}}
.phil-card.c-brick .phil-idx {{ color: var(--brick); }}
.phil-card.c-pine .phil-idx {{ color: var(--pine); }}
.phil-card.c-amber .phil-idx {{ color: var(--amber); }}
.phil-card h3 {{ font-size: clamp(13.5px, 0.98vw, 16.5px); font-weight: 800; color: var(--ink); margin-bottom: 3px; }}
.phil-card p {{ font-size: clamp(11.8px, 0.83vw, 14px); color: var(--text); line-height: 1.52; }}

.analogy-card {{
  flex: 1; background: var(--pure); border: 1.6px solid var(--ink); border-radius: 3px;
  box-shadow: 4px 4px 0 var(--ink); padding: clamp(14px, 1.7vh, 22px) clamp(16px, 1.5vw, 24px);
  display: flex; flex-direction: column; justify-content: space-between; gap: 10px; min-height: 0;
}}
.analogy-kicker {{ font-size: 12px; font-weight: 800; color: var(--pine); letter-spacing: .04em; }}
.analogy-card h3 {{ font-size: clamp(16px, 1.22vw, 21px); font-weight: 800; color: var(--ink); margin-top: 3px; line-height: 1.32; }}
.analogy-steps {{ display: flex; flex-direction: column; gap: 9px; flex: 1; justify-content: center; }}
.an-step {{
  padding: 9px 12px; background: var(--paper); border: 1px solid var(--rule);
  border-left: 3.5px solid var(--amber); border-radius: 2px;
}}
.an-step.s-pine {{ border-left-color: var(--pine); background: rgba(31, 111, 84, .055); }}
.an-step b {{ display: block; font-size: clamp(12.2px, 0.86vw, 14.5px); color: var(--ink); margin-bottom: 2px; }}
.an-step span {{ font-size: clamp(11.5px, 0.81vw, 13.5px); color: var(--text); line-height: 1.5; }}
.phil-verdict {{
  border-top: 2px solid var(--ink); padding-top: 10px;
  font-size: clamp(12.5px, 0.9vw, 15px); font-weight: 800; color: var(--ink); line-height: 1.48;
}}
.phil-verdict em {{ font-style: normal; color: var(--pine); }}

/* ==================== P03–P05 TECHNICAL DRAFTING BOARDS ==================== */
.draft-split {{ flex: 1; min-height: 0; display: grid; gap: 16px; align-items: stretch; }}
.draft-split.p03 {{ grid-template-columns: 1.68fr 0.92fr; }}
.draft-split.p04 {{ grid-template-columns: 1.15fr 1.0fr; }}
.draft-split.p05 {{ grid-template-columns: 1.38fr 0.96fr; }}

.draft-panel {{
  background: var(--draft-card); border: 1px solid var(--draft-ink);
  display: flex; flex-direction: column; min-height: 0; overflow: hidden;
}}
.draft-head {{
  padding: 8px 14px; border-bottom: 1px solid var(--draft-rule); background: var(--draft-bg);
  display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-shrink: 0;
}}
.draft-title {{ font-size: 13px; font-weight: 800; color: var(--draft-ink); white-space: nowrap; }}
.draft-tools {{ display: inline-flex; align-items: center; gap: 6px; flex-shrink: 0; }}
.d-btn {{
  height: 26px; padding: 0 11px; background: var(--draft-card);
  border: 1px solid var(--draft-rule); font-size: 12px; font-weight: 700;
  color: var(--draft-ink); cursor: pointer; white-space: nowrap; transition: all .12s;
}}
.d-btn:hover {{ border-color: var(--draft-ink); background: var(--draft-bg); }}
.d-btn.accent {{ border-color: var(--orange); color: var(--orange); background: var(--orange-bg); }}
.d-btn.accent:hover, .d-btn.on {{ background: var(--orange); border-color: var(--orange); color: #ffffff; }}

.mmd-viewport {{
  flex: 1; min-height: 0; position: relative; overflow: hidden;
  background: var(--draft-card); cursor: grab;
  background-image: radial-gradient(rgba(17,17,17,.08) 1px, transparent 1px);
  background-size: 20px 20px;
}}
.mmd-viewport:active {{ cursor: grabbing; }}
.draft-foot {{
  padding: 8px 14px; border-top: 1px solid var(--draft-rule); background: var(--draft-bg);
  font-size: clamp(12px, 0.84vw, 13.5px); color: var(--text);
  display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-shrink: 0;
}}
.draft-foot strong {{ color: var(--orange); }}

/* Mermaid Interactive Highlighting (Harmonized Warm Khaki Active + Pine Past + Brick Outgoing) */
.aos-mmd-svg {{
  width: 100%; height: 100%; display: block; user-select: none;
  --mermaid-fontFamily: 'PingFang SC', 'Noto Sans SC', 'Microsoft YaHei UI', sans-serif;
}}
.aos-mmd-svg g.mmd-node {{ cursor: pointer; transition: opacity .18s ease; }}
.aos-mmd-svg g.mmd-node rect,
.aos-mmd-svg g.mmd-node polygon,
.aos-mmd-svg g.mmd-node circle,
.aos-mmd-svg g.mmd-node path {{ transition: fill .15s ease, stroke .15s ease, stroke-width .15s ease; }}
.aos-mmd-svg g.mmd-node:hover rect,
.aos-mmd-svg g.mmd-node:hover polygon {{ fill: var(--khaki) !important; stroke: var(--ink) !important; }}
.aos-mmd-svg g.mmd-node.is-active rect,
.aos-mmd-svg g.mmd-node.is-active polygon {{ fill: var(--khaki) !important; stroke: var(--ink) !important; stroke-width: 2.5px !important; }}
.aos-mmd-svg g.mmd-node.is-neighbor rect,
.aos-mmd-svg g.mmd-node.is-neighbor polygon {{ fill: var(--blue-bg) !important; stroke: var(--blue) !important; stroke-width: 1.9px !important; }}
.aos-mmd-svg g.mmd-node.is-trace-past rect,
.aos-mmd-svg g.mmd-node.is-trace-past polygon {{ fill: var(--green-bg) !important; stroke: var(--green) !important; stroke-width: 2px !important; }}
.aos-mmd-svg g.mmd-node.is-dim {{ opacity: .22 !important; }}

.aos-mmd-svg g.mmd-edge {{ transition: opacity .18s ease; }}
.aos-mmd-svg g.mmd-edge.is-edge-out path:not(.marker),
.aos-mmd-svg g.mmd-edge.is-trace-edge path:not(.marker) {{ stroke: var(--trace-out) !important; stroke-width: 2.6px !important; }}
.aos-mmd-svg g.mmd-edge.is-edge-out path.marker,
.aos-mmd-svg g.mmd-edge.is-trace-edge path.marker {{ fill: var(--trace-out) !important; }}
.aos-mmd-svg g.mmd-edge.is-edge-in path:not(.marker) {{ stroke: var(--blue) !important; stroke-width: 2.3px !important; }}
.aos-mmd-svg g.mmd-edge.is-edge-in path.marker {{ fill: var(--blue) !important; }}
.aos-mmd-svg g.mmd-edge.is-dim {{ opacity: .16 !important; }}
.aos-mmd-svg g.mmd-elbl.is-edge-out text,
.aos-mmd-svg g.mmd-elbl.is-trace-edge text {{ fill: var(--trace-out) !important; font-weight: 800 !important; }}
.aos-mmd-svg g.mmd-elbl.is-edge-in text {{ fill: var(--blue) !important; font-weight: 700 !important; }}
.aos-mmd-svg g.mmd-elbl.is-dim {{ opacity: .16 !important; }}

/* P03 Inspector */
.insp-body {{
  flex: 1; min-height: 0; padding: clamp(14px, 1.8vh, 22px) clamp(16px, 1.4vw, 22px);
  display: flex; flex-direction: column; gap: clamp(10px, 1.4vh, 16px); overflow-y: auto;
}}
.insp-kicker {{ font-size: 12px; font-weight: 700; color: var(--orange); }}
.insp-title {{ font-size: clamp(18px, 1.35vw, 24px); font-weight: 800; color: var(--draft-ink); margin-top: 2px; }}
.insp-metric {{
  padding: clamp(12px, 1.4vh, 16px) clamp(14px, 1.2vw, 18px); border: 1px solid var(--draft-ink); background: var(--draft-bg);
  display: flex; justify-content: space-between; align-items: baseline; gap: 12px;
}}
.insp-metric strong {{ font-family: var(--mono); font-size: clamp(24px, 2vw, 34px); font-weight: 800; color: var(--orange); line-height: 1; }}
.insp-metric span {{ font-size: clamp(11.5px, 0.8vw, 13.5px); color: var(--sub); text-align: right; }}
.insp-sec {{ border-top: 1px solid var(--draft-rule); padding-top: 10px; }}
.insp-sec h4 {{ font-size: 12px; font-weight: 700; color: var(--sub); margin-bottom: 4px; }}
.insp-sec p {{ font-size: clamp(12.5px, 0.88vw, 15px); line-height: 1.62; color: var(--text); }}

.lat-wrap {{ margin-top: auto; padding-top: 12px; border-top: 1.4px solid var(--draft-ink); }}
.lat-top {{ display: flex; justify-content: space-between; font-size: 12px; font-weight: 700; margin-bottom: 7px; }}
.lat-bar {{ display: flex; height: 11px; border: 1px solid var(--draft-ink); overflow: hidden; }}
.lat-legend {{
  display: grid; grid-template-columns: repeat(2, 1fr); gap: 5px 10px; margin-top: 8px;
  font-family: var(--mono); font-size: 11.5px; color: var(--text);
}}
.lat-legend i {{ display: inline-block; width: 9px; height: 9px; margin-right: 5px; vertical-align: -1px; }}

/* P04 Metrics & GT */
.metric-strip {{
  display: grid; grid-template-columns: repeat(6, 1fr); border-top: 1px solid var(--draft-ink);
  background: var(--draft-card); flex-shrink: 0;
}}
.ms-cell {{ padding: 8px 6px; border-right: 1px solid var(--draft-rule); text-align: center; }}
.ms-cell:last-child {{ border-right: 0; }}
.ms-cell b {{ display: block; font-family: var(--mono); font-size: clamp(15px, 1.2vw, 21px); font-weight: 800; color: var(--draft-ink); }}
.ms-cell.hi b {{ color: var(--orange); }}
.ms-cell span {{ font-size: 11px; color: var(--sub); }}

.p04-pane {{ flex: 1; min-height: 0; padding: 12px 14px; display: flex; flex-direction: column; gap: 10px; overflow: hidden; }}
.metric-stage {{
  flex: 1; min-height: 0; background: #ffffff; border: 1px solid var(--draft-rule);
  display: flex; align-items: center; justify-content: center; overflow: hidden; cursor: zoom-in; padding: 4px;
}}
.metric-stage img {{ max-width: 100%; max-height: 100%; object-fit: contain; display: block; }}
.metric-note {{
  font-size: clamp(12px, 0.85vw, 14px); line-height: 1.56; color: var(--text);
  padding: 9px 12px; background: var(--draft-bg); border-left: 3px solid var(--orange); flex-shrink: 0;
}}
.gt-grid {{
  flex: 1; min-height: 0; display: grid; grid-template-columns: repeat(3, 1fr); grid-template-rows: repeat(2, 1fr); gap: 10px;
}}
.gt-item {{
  border: 1px solid var(--draft-rule); background: var(--draft-bg); display: flex; flex-direction: column;
  overflow: hidden; cursor: zoom-in; transition: border-color .14s;
}}
.gt-item:hover {{ border-color: var(--orange); }}
.gt-item img {{ flex: 1; min-height: 0; width: 100%; object-fit: cover; object-position: center 45%; background: #14161a; }}
.gt-item figcaption {{
  padding: 5px 8px; background: var(--draft-card); border-top: 1px solid var(--draft-rule);
  display: flex; flex-direction: column; gap: 1px; flex-shrink: 0;
}}
.gt-item figcaption b {{ font-size: 12px; color: var(--draft-ink); }}
.gt-item figcaption span {{ font-size: 11px; color: var(--sub); }}

/* P05 Decision Simulator */
.scen-strip {{
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 6px 14px; background: var(--draft-card); border: 1px solid var(--draft-ink); flex-shrink: 0;
}}
.scen-lbl {{ font-size: 12px; font-weight: 700; color: var(--sub); white-space: nowrap; }}
.p05-right-inner {{
  flex: 1; min-height: 0; display: grid; grid-template-columns: clamp(190px, 16.5vw, 280px) 1fr;
  gap: 14px; padding: 12px 14px; overflow: hidden;
}}
.p05-photo-col {{ display: flex; flex-direction: column; gap: 6px; min-height: 0; }}
.p05-photo-box {{
  flex: 1; min-height: 0; background: #111317; border: 1px solid var(--draft-ink);
  display: flex; align-items: center; justify-content: center; overflow: hidden; cursor: zoom-in;
}}
.p05-photo-box img {{ width: 100%; height: 100%; object-fit: contain; display: block; }}
.p05-detail {{ display: flex; flex-direction: column; gap: 10px; justify-content: center; min-width: 0; }}
.p05-act {{
  font-size: clamp(13px, 0.92vw, 15.5px); font-weight: 800; color: var(--orange);
  padding: 9px 11px; background: var(--orange-bg); border: 1px solid var(--orange);
}}
.p05-box {{
  padding: 9px 11px; border: 1px solid var(--draft-rule); background: var(--draft-bg);
  border-left: 3px solid #999; font-size: clamp(12px, 0.84vw, 14px); line-height: 1.56; color: var(--text);
}}
.p05-box.ours {{ border-left-color: var(--green); background: var(--green-bg); }}
.p05-box b {{ display: block; font-size: 12px; margin-bottom: 3px; color: var(--draft-ink); }}

/* ==================== P06 SINGLE-SCREEN CRASH CASE STAGE (ZERO SCROLL) ==================== */
.p06-stage {{
  flex: 1; min-height: 0;
  display: grid; grid-template-columns: clamp(240px, 20vw, 310px) 1fr; gap: clamp(16px, 1.8vw, 26px); align-items: stretch;
}}
.case-rail {{
  display: flex; flex-direction: column; gap: 9px; min-height: 0;
}}
.case-rail-btn {{
  flex: 1; text-align: left; cursor: pointer;
  display: grid; grid-template-columns: 34px 1fr; align-items: center; gap: 10px;
  padding: 10px 13px; background: var(--pure); border: 1.4px solid var(--ink); border-radius: 3px;
  box-shadow: 2.5px 2.5px 0 rgba(24, 26, 31, .14); transition: all .14s;
}}
.case-rail-btn:hover {{ background: var(--paper); transform: translate(-1px, -1px); box-shadow: 3.5px 3.5px 0 var(--ink); }}
.case-rail-btn.on {{
  background: var(--khaki); border-width: 1.6px; box-shadow: 3.5px 3.5px 0 var(--ink);
}}
.cr-no {{
  font-family: var(--mono); font-size: 14px; font-weight: 800; color: var(--sub);
  text-align: center;
}}
.case-rail-btn.on .cr-no {{ color: var(--pine); }}
.cr-main {{ display: flex; flex-direction: column; gap: 2px; min-width: 0; }}
.cr-main b {{ font-size: clamp(13px, 0.92vw, 15px); color: var(--ink); line-height: 1.28; }}
.cr-main em {{ font-style: normal; font-size: 11.5px; color: var(--sub); }}

.rail-foot {{
  padding: 10px 12px; background: var(--pine-bg); border: 1.3px solid var(--pine); border-radius: 3px;
  font-size: 12px; line-height: 1.45; color: var(--ink); flex-shrink: 0;
}}
.rail-foot b {{ color: var(--pine); display: block; font-family: var(--mono); margin-bottom: 2px; }}

.p06-viewer {{
  background: var(--pure); border: 1.6px solid var(--ink); border-radius: 3px;
  box-shadow: 4px 4px 0 var(--ink); padding: clamp(14px, 1.8vh, 22px) clamp(18px, 1.8vw, 26px);
  display: grid; grid-template-columns: clamp(230px, 21vw, 340px) 1fr; gap: clamp(18px, 2vw, 28px);
  min-height: 0; align-items: stretch;
}}
.p06-media {{ display: flex; flex-direction: column; gap: 8px; min-height: 0; }}
.p06-img-box {{
  flex: 1; min-height: 0; background: #14161a; border: 1.4px solid var(--ink);
  display: flex; align-items: center; justify-content: center; overflow: hidden; cursor: zoom-in;
}}
.p06-img-box img {{ width: 100%; height: 100%; object-fit: contain; display: block; }}
.p06-cap {{ font-size: 12px; color: var(--sub); line-height: 1.45; flex-shrink: 0; }}

.p06-copy {{ display: flex; flex-direction: column; justify-content: center; gap: 16px; min-height: 0; }}
.p06-badges {{ display: flex; align-items: center; gap: 10px; }}
.p06-no {{
  font-family: var(--mono); font-size: 12px; font-weight: 800;
  padding: 2px 9px; background: var(--ink); color: #ffffff; border-radius: 2px;
}}
.p06-tag {{
  font-size: 12px; font-weight: 700; padding: 2px 9px;
  background: var(--khaki); border: 1px solid var(--ink); border-radius: 2px;
}}
.p06-copy h3 {{ font-size: clamp(19px, 1.48vw, 26px); font-weight: 800; color: var(--ink); line-height: 1.28; }}
.p06-steps {{ display: flex; flex-direction: column; gap: clamp(9px, 1.2vh, 13px); }}
.p06-step {{
  padding: clamp(10px, 1.2vh, 14px) clamp(12px, 1.1vw, 16px);
  background: var(--paper); border: 1px solid var(--rule); border-left: 4px solid var(--ink); border-radius: 2px;
}}
.p06-step.s-why {{ border-left-color: var(--brick); background: var(--brick-bg); }}
.p06-step.s-fix {{ border-left-color: var(--amber); background: var(--amber-bg); }}
.p06-step.s-res {{ border-left-color: var(--pine); background: var(--pine-bg); }}
.p06-step b {{ display: block; font-size: 12.5px; font-weight: 800; margin-bottom: 3px; color: var(--ink); }}
.p06-step p {{ font-size: clamp(12.5px, 0.9vw, 15px); line-height: 1.56; color: var(--text); }}

/* ==================== P07 SINGLE-SCREEN GALLERY STAGE + FILMSTRIP (ZERO SCROLL) ==================== */
.p07-wrap {{ flex: 1; min-height: 0; display: flex; flex-direction: column; gap: 12px; }}
.p07-main {{
  flex: 1; min-height: 0;
  background: var(--pure); border: 1.6px solid var(--ink); border-radius: 3px;
  box-shadow: 4px 4px 0 var(--ink); padding: clamp(14px, 1.7vh, 20px) clamp(18px, 1.8vw, 26px);
  display: flex; flex-direction: column; overflow: hidden;
}}

/* Split Mode inside P07 */
.p07-split-view {{
  flex: 1; min-height: 0;
  display: grid; grid-template-columns: 1fr 1fr 0.92fr; gap: clamp(14px, 1.5vw, 22px); align-items: stretch;
}}
.split-frame {{
  background: #14161a; border: 1.4px solid var(--ink); position: relative;
  display: flex; align-items: center; justify-content: center; overflow: hidden; cursor: zoom-in; min-height: 0;
}}
.split-frame img {{ width: 100%; height: 100%; object-fit: contain; display: block; }}
.split-lbl {{
  position: absolute; left: 9px; bottom: 9px;
  padding: 3px 9px; background: rgba(24, 26, 31, .88); color: #ffffff;
  font-size: 12px; font-weight: 700; border: 1px solid rgba(255,255,255,.28);
}}
.split-copy {{
  display: flex; flex-direction: column; justify-content: center; gap: 14px;
  padding: 6px 4px;
}}
.split-copy h3 {{ font-size: clamp(19px, 1.4vw, 25px); font-weight: 800; line-height: 1.28; color: var(--ink); }}
.split-copy p {{ font-size: clamp(13px, 0.9vw, 15px); line-height: 1.64; color: var(--text); }}
.split-pts {{ display: flex; flex-direction: column; gap: 8px; }}
.split-pt {{
  padding: 9px 12px; background: var(--paper); border: 1px solid var(--rule);
  border-left: 3.5px solid var(--pine); font-size: clamp(12px, 0.85vw, 14px); line-height: 1.5; color: var(--text);
}}
.native-video-stage {{
  flex: 1; min-height: 0; display: none; align-items: center; justify-content: center; background: #000;
  border: 1.4px solid var(--ink);
}}
.native-video-stage.ready {{ display: flex; }}
.native-video-stage video {{ width: 100%; height: 100%; object-fit: contain; }}

/* Single Milestone Mode inside P07 */
.p07-single-view {{
  flex: 1; min-height: 0;
  display: grid; grid-template-columns: clamp(260px, 24vw, 390px) 1fr; gap: clamp(20px, 2.2vw, 34px); align-items: stretch;
}}
.p07-single-img {{
  background: #14161a; border: 1.4px solid var(--ink); position: relative;
  display: flex; align-items: center; justify-content: center; overflow: hidden; cursor: zoom-in; min-height: 0;
}}
.p07-single-img img {{ width: 100%; height: 100%; object-fit: contain; display: block; }}
.p07-single-copy {{
  display: flex; flex-direction: column; justify-content: center; gap: 16px; max-width: 680px;
}}
.p07-mile-big {{
  font-family: var(--mono); font-size: clamp(30px, 2.6vw, 46px); font-weight: 800; color: var(--pine); line-height: 1;
}}
.p07-single-copy h3 {{ font-size: clamp(21px, 1.55vw, 28px); font-weight: 800; color: var(--ink); line-height: 1.28; }}
.p07-single-copy p {{ font-size: clamp(13.5px, 0.96vw, 16.5px); line-height: 1.72; color: var(--text); }}

/* Bottom 8-Thumbnail Filmstrip */
.filmstrip {{
  display: grid; grid-template-columns: repeat(8, minmax(0, 1fr)); gap: 9px;
  height: clamp(78px, 11vh, 102px); flex-shrink: 0;
}}
.film-btn {{
  display: flex; align-items: center; gap: 8px; padding: 6px 8px; text-align: left;
  background: var(--pure); border: 1.35px solid var(--ink); border-radius: 3px; cursor: pointer;
  overflow: hidden; transition: all .14s;
}}
.film-btn:hover {{ background: var(--paper); transform: translateY(-2px); box-shadow: 2.5px 2.5px 0 var(--ink); }}
.film-btn.on {{ background: var(--khaki); border-width: 1.6px; box-shadow: 3px 3px 0 var(--ink); }}
.film-btn img {{
  width: 38px; height: 100%; object-fit: cover; border: 1px solid var(--ink); flex-shrink: 0; background: #14161a;
}}
.fb-meta {{ display: flex; flex-direction: column; gap: 2px; min-width: 0; }}
.fb-meta b {{ font-family: var(--mono); font-size: clamp(11px, 0.78vw, 13px); color: var(--ink); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.film-btn.on .fb-meta b {{ color: var(--pine); }}
.fb-meta em {{ font-style: normal; font-size: 11px; color: var(--sub); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}

/* ==================== P08 CLOSING ==================== */
.p08-grid {{
  flex: 1; min-height: 0;
  display: grid; grid-template-columns: 1.04fr 0.96fr; gap: clamp(16px, 1.8vw, 28px); align-items: stretch;
}}
.takeaway-stack {{ display: flex; flex-direction: column; gap: clamp(10px, 1.3vh, 16px); }}
.take-card {{
  flex: 1; background: var(--pure); border: 1.5px solid var(--ink); border-radius: 3px;
  box-shadow: 3.5px 3.5px 0 var(--ink); padding: clamp(12px, 1.5vh, 18px) clamp(16px, 1.4vw, 22px);
  display: grid; grid-template-columns: 44px 1fr; gap: 12px; align-items: center;
}}
.take-no {{ font-family: var(--mono); font-size: clamp(22px, 1.7vw, 30px); font-weight: 800; color: var(--pine); line-height: 1; }}
.take-card h3 {{ font-size: clamp(15px, 1.1vw, 19px); font-weight: 800; color: var(--ink); margin-bottom: 4px; }}
.take-card p {{ font-size: clamp(12px, 0.84vw, 14px); line-height: 1.55; color: var(--text); }}

.next-card {{
  background: var(--pure); border: 1.6px solid var(--ink); border-radius: 3px;
  box-shadow: 4px 4px 0 var(--ink); padding: clamp(14px, 1.6vh, 20px) clamp(16px, 1.4vw, 22px);
  display: flex; flex-direction: column; justify-content: space-between; gap: 10px;
  min-height: 0; overflow: hidden;
}}
.next-card h3 {{ font-size: clamp(16px, 1.2vw, 20px); font-weight: 800; color: var(--ink); }}
.ocean-callout {{
  display: grid; grid-template-columns: 156px 1fr; gap: 14px; align-items: stretch;
  flex: 1; min-height: 0;
}}
.ocean-shot {{
  display: flex; flex-direction: column; gap: 5px; min-height: 0;
}}
.ocean-img-wrap {{
  position: relative; flex: 1; min-height: 0; overflow: hidden;
  border: 1.4px solid var(--ink); border-radius: 2px; background: #14161a;
  display: flex; align-items: center; justify-content: center; cursor: zoom-in;
}}
.ocean-img-wrap img {{
  width: 100%; height: 100%; object-fit: contain; display: block;
}}
.ocean-shot span {{
  font-family: var(--mono); font-size: 10.5px; color: var(--sub); text-align: center; line-height: 1.25;
}}
.next-list {{ display: flex; flex-direction: column; gap: 8px; justify-content: center; }}
.next-row {{
  padding: 8px 10px; background: var(--paper); border: 1px solid var(--rule);
  border-left: 3.5px solid var(--amber); border-radius: 2px;
}}
.next-row b {{ display: block; font-size: clamp(12px, 0.84vw, 13.5px); color: var(--ink); margin-bottom: 2px; }}
.next-row span {{ font-size: clamp(11.5px, 0.78vw, 13px); color: var(--text); line-height: 1.45; }}

.cmd-block {{
  padding: 9px 12px; background: var(--paper); border: 1.3px solid var(--ink); border-radius: 2px;
}}
.cmd-block span {{ display: block; font-size: 11px; font-weight: 700; color: var(--sub); margin-bottom: 4px; }}
.cmd-block pre {{
  font-family: var(--mono); font-size: clamp(10.5px, 0.72vw, 12px); line-height: 1.45;
  color: var(--ink); white-space: pre-wrap; word-break: break-all;
}}
.thanks-line {{
  border-top: 2px solid var(--ink); padding-top: 9px;
  display: flex; justify-content: space-between; align-items: baseline; gap: 10px;
  font-size: clamp(13.5px, 0.96vw, 16.5px); font-weight: 800; color: var(--ink);
}}
.thanks-line em {{ font-style: normal; font-size: 12px; font-weight: 700; color: var(--pine); white-space: nowrap; }}

/* ==================== INLINE WHEEL-ZOOM HUD & LIGHTBOX ==================== */
.iz-host {{ position: relative; overflow: hidden; user-select: none; }}
.iz-host img {{ transform-origin: center center; will-change: transform; -webkit-user-drag: none; }}
.iz-host.iz-zoomed {{ cursor: grab !important; }}
.iz-host.iz-dragging {{ cursor: grabbing !important; }}
.iz-host.iz-video-mode .zoom-hud {{ display: none !important; }}
.repo-pill {{
  display: inline-flex; align-items: center; gap: 6px;
  padding: 4px 10px; background: var(--khaki); color: var(--ink);
  border: 1.3px solid var(--ink); border-radius: 3px;
  font-family: var(--mono); font-size: 11.5px; font-weight: 800;
  text-decoration: none; transition: background .12s, color .12s;
}}
.repo-pill:hover {{ background: var(--pine); color: #ffffff; border-color: var(--pine); }}
.zoom-hud {{
  position: absolute; right: 8px; bottom: 8px; z-index: 6;
  display: inline-flex; align-items: center; gap: 5px;
  padding: 3px 7px; border-radius: 3px;
  background: rgba(24, 26, 31, .84); color: #f7f6f2;
  border: 1px solid rgba(255,255,255,.22);
  font-family: var(--mono); font-size: 11px; line-height: 1.2;
  opacity: 0; transition: opacity .14s ease; pointer-events: auto;
}}
.iz-host:hover .zoom-hud, .iz-host.iz-zoomed .zoom-hud {{ opacity: 1; }}
.zoom-hud-btn {{
  padding: 1px 6px; border-radius: 2px; border: 1px solid rgba(255,255,255,.28);
  background: rgba(255,255,255,.10); color: #ffffff;
  font-family: var(--sans); font-size: 10.5px; font-weight: 700; cursor: pointer;
}}
.zoom-hud-btn:hover {{ background: rgba(255,255,255,.26); }}
.zoom-hud-reset {{ display: none; }}
.iz-host.iz-zoomed .zoom-hud-reset {{ display: inline-block; }}

.clip-row {{ display: flex; flex-wrap: wrap; gap: 7px; margin-top: 7px; }}
.clip-pill {{
  display: inline-flex; align-items: center; gap: 5px;
  padding: 3px 9px; background: var(--khaki); color: var(--ink);
  border: 1.2px solid var(--ink); border-radius: 2px;
  font-size: 11.5px; font-weight: 700; cursor: pointer;
  transition: background .12s, color .12s;
}}
.clip-pill:hover {{ background: var(--pine); color: #ffffff; border-color: var(--pine); }}
.clip-pill.full {{ width: 100%; justify-content: center; margin-top: 2px; padding: 4px 6px; font-size: 11px; }}

.adb-deep-btn {{
  display: inline-flex; align-items: center; justify-content: space-between; gap: 8px;
  width: 100%; padding: 8px 12px; background: var(--khaki); color: var(--ink);
  border: 1.3px solid var(--ink); border-radius: 3px; cursor: pointer;
  font-size: 12.5px; font-weight: 800; transition: background .12s, color .12s;
}}
.adb-deep-btn:hover {{ background: var(--pine); color: #ffffff; border-color: var(--pine); }}
.adb-modal-grid {{
  padding: 18px 20px; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; align-items: stretch;
}}
.adb-card {{
  background: var(--pure); border: 1.4px solid var(--ink); border-top: 4px solid var(--pine);
  border-radius: 3px; padding: 14px 16px; display: flex; flex-direction: column; gap: 8px;
}}
.adb-card.c-amber {{ border-top-color: var(--amber); }}
.adb-card.c-ink {{ border-top-color: var(--ink); }}
.adb-kicker {{ font-family: var(--mono); font-size: 11px; font-weight: 800; color: var(--pine); }}
.adb-card.c-amber .adb-kicker {{ color: var(--amber); }}
.adb-card.c-ink .adb-kicker {{ color: var(--sub); }}
.adb-card h4 {{ font-size: 15px; font-weight: 800; color: var(--ink); line-height: 1.35; }}
.adb-card p {{ font-size: 13px; color: var(--text); line-height: 1.62; }}
.adb-code {{
  margin-top: auto; padding: 7px 9px; background: var(--paper); border: 1px solid var(--rule);
  border-radius: 2px; font-family: var(--mono); font-size: 11px; color: var(--ink); line-height: 1.45;
  white-space: pre-wrap; word-break: break-all;
}}

/* VIDEO SHOWCASE MODAL */
.video-modal {{
  position: fixed; inset: 0; z-index: 230;
  background: rgba(18, 20, 24, .82); backdrop-filter: blur(4px);
  display: none; align-items: center; justify-content: center; padding: 24px;
}}
.video-modal.open {{ display: flex; }}
.vm-card {{
  width: min(920px, 92vw); max-height: 90vh; overflow: hidden;
  background: var(--paper); border: 1.8px solid var(--ink); border-radius: 4px;
  box-shadow: 7px 7px 0 var(--ink); display: flex; flex-direction: column;
}}
.vm-body {{ padding: 14px 16px; display: flex; flex-direction: column; gap: 8px; }}
.vm-stage {{
  background: #0d0f12; border: 1.4px solid var(--ink); border-radius: 2px;
  display: flex; align-items: center; justify-content: center; overflow: hidden;
  max-height: 68vh;
}}
.vm-stage video {{ max-width: 100%; max-height: 68vh; display: block; object-fit: contain; }}
.vm-cap {{ font-size: 12.5px; color: var(--sub); line-height: 1.45; }}

/* ==================== ZOOMABLE & DRAGGABLE LIGHTBOX ==================== */
.lightbox {{
  position: fixed; inset: 0; z-index: 260;
  background: rgba(18, 20, 24, .90); backdrop-filter: blur(5px);
  display: none; flex-direction: column; align-items: center; justify-content: center;
  overflow: hidden; user-select: none;
}}
.lightbox.open {{ display: flex; }}
.lb-viewport {{
  position: relative; width: 100%; height: 100%;
  display: flex; align-items: center; justify-content: center;
  overflow: hidden; cursor: grab;
}}
.lb-viewport.dragging {{ cursor: grabbing; }}
.lightbox img {{
  max-width: 90vw; max-height: 84vh; object-fit: contain;
  border: 2px solid #ffffff; background: #111; box-shadow: 0 20px 60px rgba(0,0,0,.55);
  transform-origin: center center; will-change: transform;
  pointer-events: none;
}}
.lb-bar {{
  position: fixed; bottom: 20px; left: 50%; transform: translateX(-50%); z-index: 270;
  display: inline-flex; align-items: center; gap: 12px;
  padding: 7px 14px; background: rgba(24, 26, 31, .92);
  border: 1px solid rgba(255,255,255,.28); color: #f7f6f2; font-size: 13px;
  box-shadow: 0 8px 28px rgba(0,0,0,.45); max-width: 92vw;
}}
.lb-cap {{ font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 52vw; }}
.lb-zoom-lbl {{ font-family: var(--mono); font-size: 12px; color: #c7d2c9; min-width: 44px; text-align: center; }}
.lb-btn {{
  padding: 3px 9px; background: rgba(255,255,255,.10); border: 1px solid rgba(255,255,255,.26);
  color: #ffffff; font-size: 12px; font-weight: 700; cursor: pointer; white-space: nowrap;
}}
.lb-btn:hover {{ background: rgba(255,255,255,.22); }}
.lb-hint {{ font-size: 11.5px; color: #a7adb7; white-space: nowrap; }}
</style>
</head>
<body>
<main class="deck-stage" id="deckStage">
  <!-- UNIFIED TOP BAR -->
  <header class="deck-topbar">
    <div class="tb-brand">
      <span class="tb-badge" id="tbSlideNo">01</span>
      <span class="tb-title" id="tbTitle">熊大快跑 · YOLO 与状态机控制</span>
    </div>
    <div class="tb-progress" id="tbProgress" aria-label="章节进度"></div>
    <div id="deckPicker"></div>
  </header>

  <!-- SLIDES VIEWPORT -->
  <div class="slides-viewport">

    <!-- ==================== P01 COVER ==================== -->
    <section class="slide active" id="slide-p01" data-idx="0">
      <div class="cover-grid">
        <div class="cover-left">
          <div>
            <div class="cover-tag">深度学习课程实践 · YOLO26n + 透视几何 + 状态机</div>
            <h1 class="cover-title">熊大快跑<br/><em>基于 YOLO 与状态机的跑酷控制</em></h1>
            <p class="cover-desc">
              高速 3D 跑酷中，障碍外观随光照与地形剧烈变化，而避障动作必须严守毫秒级几何边界。我们将任务拆回三个各司其职的层次：<strong>单一轻量 YOLO 负责看懂物体与姿态，透视几何负责标定三条跑道，分级状态机负责守住保命底线</strong>——单局实测推进至 <strong>10,604 米 · 2,071 枚金币</strong>，并在零浅海训练样本下自主闯入 8,613 米浅海。
            </p>
          </div>

          <div class="kpi-quad">
            <div class="kpi-card k-pine">
              <div class="kpi-val">10,604 m</div>
              <div class="kpi-lbl">单局最高实测里程</div>
              <div class="kpi-sub">途经森林、峡谷藤蔓、海滩与弯道路段</div>
            </div>
            <div class="kpi-card k-pine">
              <div class="kpi-val">8,613 m</div>
              <div class="kpi-lbl">无浅海训练样本下进入浅海</div>
              <div class="kpi-sub">目标识别与跑道定位分离带来的跨场景迁移</div>
            </div>
            <div class="kpi-card k-amber">
              <div class="kpi-val">2.0 ms</div>
              <div class="kpi-lbl">单帧视觉推理耗时</div>
              <div class="kpi-sub">704 帧 16 类验证集 mAP50 为 92.6% · 后台抓屏 52.7 FPS</div>
            </div>
            <div class="kpi-card k-amber">
              <div class="kpi-val">2,071 枚</div>
              <div class="kpi-lbl">单局最高实测金币</div>
              <div class="kpi-sub">在安全避障前提下优先选择高金币车道</div>
            </div>
          </div>
        </div>

        <aside class="cover-right">
          <div class="specimen-head">
            <span style="font-size:12.5px;font-weight:700;color:var(--sub);white-space:nowrap">实机视角</span>
            <div class="u-tabs" id="coverTabs" style="gap:12px">
              <button type="button" class="u-tab on" id="coverVideoTab" data-cvideo="assets/clip_10604.mp4" data-cposter="assets/poster_10604.webp" data-ctext="10,604 米 · 2,071 金币双屏实拍（左原生 · 右识别与透视三道）">10,604m 实拍</button>
              <button type="button" class="u-tab" data-cvideo="assets/demo_split.mp4" data-cposter="assets/poster_10604.webp" data-ctext="27 秒三幕双屏精华：10,604m 森林 → 4,155m 峡谷藤蔓 → 7,625m 浅海">三幕精华</button>
              <button type="button" class="u-tab" data-cimg="assets/run_8613_ocean_ar.webp" data-ctext="8,613 米 · 浅海路段实机画面（1,010 金币）">8,613m 浅海</button>
              <button type="button" class="u-tab" data-cimg="assets/run_7619_curve_ar.webp" data-ctext="7,619 米 · 弯曲林荫跑道实机画面">7,619m 弯道</button>
            </div>
          </div>
          <div class="specimen-stage iz-video-mode" id="coverStage" style="cursor:default">
            <img id="coverImg" src="assets/run_10375_ar.webp" alt="熊大快跑实机视觉画面" style="display:none" />
            <video id="coverVideo" controls playsinline loop preload="metadata" poster="assets/poster_10604.webp" src="assets/clip_10604.mp4" style="display:block;width:100%;height:100%;object-fit:contain;background:#0f1115"></video>
          </div>
          <div class="specimen-cap">
            <span id="coverCap">10,604 米 · 2,071 金币双屏实拍（左原生 · 右识别与透视三道）</span>
            <b id="coverHint">点击播放 / 暂停</b>
          </div>
        </aside>
      </div>
    </section>

    <!-- ==================== P02 ROUTE COMPARISON ==================== -->
    <section class="slide" id="slide-p02" data-idx="1">
      <div class="slide-head">
        <div class="sh-lead">
          <span class="sh-num">02</span>
          <h2>三条常见路线，各自卡在哪一道边界上？</h2>
        </div>
        <div class="sh-sub">点击左侧图卡展开案例浮窗详解，悬停自动联动高亮右侧对比列</div>
      </div>

      <div class="p02-grid">
        <div class="route-rail" id="p02RouteRail">
          <button type="button" class="route-card" data-route="template" data-rcol="1">
            <div class="rc-thumb" style="background:#f7f6f2">
              <img src="assets/route_template_fsm.webp" alt="MaaDebugger 模板匹配调试框与 MaaPipelineEditor 状态机编排" style="object-fit:contain" />
            </div>
            <div class="rc-body">
              <div class="rc-top">
                <span class="rc-kicker">路线 01</span>
                <span class="rc-open">点击图解 ↗</span>
              </div>
              <h3>模板匹配 + 状态机</h3>
              <p>静态 UI 按钮极稳且白盒可控，但面对 3D 缩放与旋转物体迅速失效。</p>
              <span class="rc-rep">代表：明日方舟 MAA · 原神 BetterGI</span>
            </div>
          </button>

          <button type="button" class="route-card" data-route="cnn" data-rcol="2">
            <div class="rc-thumb" style="background:#0d0f12">
              <img src="assets/route_cnn_subway.webp" alt="海绵宝宝版地铁跑酷整图分类原型" style="object-fit:contain" />
            </div>
            <div class="rc-body">
              <div class="rc-top">
                <span class="rc-kicker">路线 02 · 灵感起点</span>
                <span class="rc-open">点击图解 ↗</span>
              </div>
              <h3>整图模式识别（CNN）</h3>
              <p>把整帧画面直接映射为按键，换地形底色或遇复合障碍容易漂移撞车。</p>
              <span class="rc-rep">代表：B 站海绵宝宝《地铁跑酷》原型</span>
            </div>
          </button>

          <button type="button" class="route-card" data-route="rl" data-rcol="3">
            <div class="rc-thumb" style="background:#f7f6f2">
              <img src="assets/route_rl_mario.webp" alt="Super Mario Bros. PPO 1000万步训练曲线与灰度状态张量" style="object-fit:contain" />
            </div>
            <div class="rc-body">
              <div class="rc-top">
                <span class="rc-kicker">路线 03</span>
                <span class="rc-open">点击图解 ↗</span>
              </div>
              <h3>端到端强化学习</h3>
              <p>依赖开源模拟器多开百倍加速；闭源手游 25 FPS 且稀有关卡极难收敛。</p>
              <span class="rc-rep">代表：Super Mario PPO / DQN · Atari</span>
            </div>
          </button>
        </div>

        <div class="p02-right">
          <div class="cmp-wrap">
            <table class="lc-table" id="p02Table">
              <thead>
                <tr>
                  <th>维度</th>
                  <th data-route="template" data-rcol="1">模板匹配 + 状态机 ↗</th>
                  <th data-route="cnn" data-rcol="2">整图模式识别 ↗</th>
                  <th data-route="rl" data-rcol="3">端到端强化学习 ↗</th>
                  <th class="col-ours">本方案：YOLO + 透视 + 状态机</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td class="col-dim">3D 视觉适应</td>
                  <td data-rcol="1">认固定贴图，3D 缩放旋转易失效</td>
                  <td data-rcol="2">强依赖背景，换海滩或肤色易崩</td>
                  <td data-rcol="3">4,000m 峡谷与浅海太稀有难泛化</td>
                  <td class="col-ours">唯一 YOLO 认 3D 物体，零样本进浅海</td>
                </tr>
                <tr>
                  <td class="col-dim">数据成本</td>
                  <td data-rcol="1">免训练，但需手截大量 UI 模板</td>
                  <td data-rcol="2">需数千帧人工示范，换图要重录</td>
                  <td data-rcol="3">实机 25 FPS 训千万帧需连跑数天</td>
                  <td class="col-ours">704 帧 16 类即达 92.6% 精度</td>
                </tr>
                <tr>
                  <td class="col-dim">可解释排错</td>
                  <td data-rcol="1">状态机白盒可控，排错快</td>
                  <td data-rcol="2">只出按键概率，撞车原因难查</td>
                  <td data-rcol="3">黑盒调奖励像盲盒，重训易遗忘</td>
                  <td class="col-ours">沿用状态机白盒 + 140 帧黑匣子定位</td>
                </tr>
                <tr>
                  <td class="col-dim">空间定位</td>
                  <td data-rcol="1">擅长 2D 固定按钮与静态界面</td>
                  <td data-rcol="2">无显式左中右车道概念</td>
                  <td data-rcol="3">空间位置隐式混在黑盒权重里</td>
                  <td class="col-ours">透视几何把 2D 框精确映射到三跑道</td>
                </tr>
                <tr>
                  <td class="col-dim">特殊关卡</td>
                  <td data-rcol="1">擅长定时流程，不善高速避障</td>
                  <td data-rcol="2">无法处理四连藤蔓与无敌计时</td>
                  <td data-rcol="3">稀疏奖励极难学出四连藤蔓节拍</td>
                  <td class="col-ours">状态机直接接管四连摆荡与骑虎无敌</td>
                </tr>
              </tbody>
            </table>
          </div>

          <div class="principle-band">
            <div class="princ-card">
              <b>状态机负责决策与排错</b>
              <p>与 MAA 等脚本思路一致：关卡状态机 + 五级规则 + 21 项单元测试，逻辑透明、便于定位问题。</p>
            </div>
            <div class="princ-card b2">
              <b>单一轻模型负责目标检测</b>
              <p>运行时仅用 1 个 5.2 MB 目标检测模型替代模板匹配（2.0 ms）；界面与场景切换仍用颜色统计。</p>
            </div>
            <div class="princ-card b3">
              <b>几何标定连接识别与控制</b>
              <p>透视三道线与延迟拟合把检测框映射为跑道与时机；后续如需优化高阶策略，可在规则兜底之上叠加 RL。</p>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- ==================== P02B ENGINEERING PHILOSOPHY ==================== -->
    <section class="slide" id="slide-p02b" data-idx="2">
      <div class="slide-head">
        <div class="sh-lead">
          <span class="sh-num">03</span>
          <h2>同样面对数据与算力约束，为什么放弃端到端强化学习？</h2>
        </div>
        <div class="sh-sub">从不可逆的前期沉没成本，到 World Labs Atlas 以二维视角绕开三维数据瓶颈的同构取舍</div>
      </div>

      <div class="phil-grid">
        <div class="phil-left">
          <div class="thesis-banner">
            <b>可以先定高目标再逐步降级，但端到端强化学习的前期沉没成本几乎不可逆</b>
            <p>
              端到端强化学习在跑通基本避障前，需要先解决闭源模拟器加速、多开采样、奖励函数设计与长时间训练；一旦在稀有关卡收敛困难，前期搭建的训练链路与权重很难直接复用到规则方案中。<strong>在有限算力与课程周期内，优先选择可控、可验证的方案更为务实。</strong>
            </p>
          </div>

          <div class="phil-stack">
            <div class="phil-card c-brick">
              <div class="phil-idx">×</div>
              <div>
                <h3>不选端到端强化学习的原因</h3>
                <p>闭源手游帧率受限于实机渲染（约 25 FPS），无法百倍加速采样；4,000 米藤蔓与 8,000 米浅海出现频率极低，黑盒训练收敛成本高且难以定点修补单个错误。</p>
                <div class="clip-row">
                  <button type="button" class="clip-pill" data-video-src="assets/clip_vine.mp4" data-video-title="实机双屏 · 4,155 米峡谷四连藤蔓摆荡" data-video-cap="左：MuMu 原生实机画面；右：状态机自动接管峡谷藤蔓长按序列，单局跑至 4,000+ 米才偶遇一次">▶ 实拍：4,155m 峡谷藤蔓 (7s)</button>
                  <button type="button" class="clip-pill" data-video-src="assets/clip_ocean.mp4" data-video-title="实机双屏 · 7,625 米浅海零样本闯关与碰撞" data-video-cap="左：MuMu 原生实机画面；右：自动切换 ocean 场景并推进数百米，最终因未训练浅海木栅栏而撞停">▶ 实拍：7,625m 浅海路段 (8s)</button>
                </div>
              </div>
            </div>
            <div class="phil-card c-pine">
              <div class="phil-idx">✓</div>
              <div>
                <h3>沿用「状态机」思路的契合点</h3>
                <p>保留传统自动化脚本的白盒特性：每次遇到新场景或失败案例，都能对应修改明确的判断条件并补写回归测试，迭代成本低、效果可累积。</p>
              </div>
            </div>
            <div class="phil-card c-amber">
              <div class="phil-idx">↑</div>
              <div>
                <h3>相对「整图分类」的改进</h3>
                <p>不让分类网络直接死记整张画面纹理，而是将单一轻量 YOLO 限定在 3D 目标与姿态检测上，配合透视几何划分车道，减少对背景外观的依赖。</p>
              </div>
            </div>
          </div>
        </div>

        <aside class="phil-right">
          <div class="analogy-card">
            <div>
              <div class="analogy-kicker">跨领域参考 · 从 3D 生成看问题拆解</div>
              <h3>World Labs（Atlas）的相似取舍：用 2D 视角绕开 3D 数据瓶颈</h3>
            </div>

            <div class="analogy-steps">
              <div class="an-step">
                <b>1. 现实约束：高质量 3D 数据稀缺</b>
                <span>三维资产训练数据远少于二维图像；而早期单点 360° 全景图只有单个光心，缺少背面与遮挡区域信息，直接转 3D 高斯泼溅在移动视角时容易出现空洞。</span>
              </div>
              <div class="an-step">
                <b>2. 务实解法：先解决“多视角一致的图”</b>
                <span>Atlas 并没有强行堆砌海量 3D 监督，而是利用丰富的 2D 视频训练多视角一致生成（<em>Views are all you need</em>），再衔接 3D 高斯泼溅输出完整三维场景。</span>
              </div>
              <div class="an-step s-pine">
                <b>3. 回到本项目：按现有条件选最优解</b>
                <span>工程实践的关键在于结果是否可靠、可复现，而不在于原理是否复杂。在当前条件下，采用 <strong>YOLO 识别 + 透视定位 + 状态机控制</strong> 是投入产出比最高的路线。</span>
              </div>
            </div>

            <div class="phil-verdict">
              小结：<em>先以可控架构稳定达成目标结果</em>，后续如有更高要求，再在规则兜底之上叠加轻量学习模块。
            </div>
          </div>
        </aside>
      </div>
    </section>

    <!-- ==================== P03 SYSTEM ARCHITECTURE ==================== -->
    <section class="slide stage-draft" id="slide-p03" data-idx="3">
      <div class="slide-head">
        <div class="sh-lead">
          <span class="sh-num">04</span>
          <h2>从单帧避障到无人值守：实机运行与智能体排查循环</h2>
        </div>
        <div class="sh-sub">前台由轻量视觉与状态机实时响应，后台由定时巡检智能体读取死前 140 帧与日志定点修补</div>
      </div>

      <div class="draft-split p03">
        <div class="draft-panel">
          <div class="draft-head">
            <span class="draft-title">实机运行与智能体日志排查流程</span>
            <div class="draft-tools">
              <button type="button" class="d-btn accent" id="archPlayBtn">逐步回放</button>
              <button type="button" class="d-btn" id="archFit">重置视图</button>
              <button type="button" class="d-btn" data-focus-slide="slide-p03">展宽画布</button>
            </div>
          </div>
          <div class="mmd-viewport" id="archMmdWrap">
            {svgs["arch_pipeline"]}
          </div>
          <div class="draft-foot">
            <span id="archTraceText">点击任意模块查看上下游分工，或点右上角「逐步回放」追踪单帧走向。</span>
            <span class="mono" style="font-size:11.5px;color:var(--sub)">滚轮缩放 · 拖拽平移</span>
          </div>
        </div>

        <aside class="draft-panel">
          <div class="draft-head">
            <span class="draft-title">模块详情</span>
            <span style="font-size:12px;font-weight:700;color:var(--orange)" id="archNodeBadge">采集层</span>
          </div>
          <div class="insp-body">
            <div>
              <div class="insp-kicker" id="archSpecLayer">实机运行 · 后台抓屏</div>
              <h3 class="insp-title" id="archSpecTitle">调用模拟器底层接口后台抓屏</h3>
            </div>
            <div class="insp-metric">
              <strong id="archSpecMetric">52.7 FPS</strong>
              <span id="archSpecMetricSub">约 18.9 ms / 次 · 切到后台照样自动跑</span>
            </div>
            <div class="insp-sec">
              <h4>负责解决什么问题</h4>
              <p id="archSpecRole">不依赖传统桌面录屏，而是直接调用 MuMu 模拟器底层画面接口取图（配合 ADB 后台发送触控）。就算把模拟器切到后台、自己在主屏干别的事，脚本照样能拿实机画面自动跑酷。</p>
            </div>
            <div class="insp-sec">
              <h4>上下游衔接</h4>
              <p id="archSpecIo">把干净无遮挡的实机画面同时送给 YOLO 识图与跑道/场景判断。</p>
            </div>

            <button type="button" class="adb-deep-btn" id="openAdbModal">
              <span>展开专题：ADB 后台调试原理 · 藤蔓异步解耦 · 跨设备扩展</span>
              <span>↗</span>
            </button>

            <div class="lat-wrap">
              <div class="lat-top">
                <span>单帧耗时拆解（实测稳态 25–35 Hz）</span>
                <span style="color:var(--orange)">合计约 26.3 ms</span>
              </div>
              <div class="lat-bar">
                <div style="width:71.8%;background:#181a1f" title="后台抓屏 18.9ms"></div>
                <div style="width:7.6%;background:#1f6f54" title="YOLO26n 识别 2.0ms"></div>
                <div style="width:5.4%;background:#b86b24" title="跑道划分与决策 1.4ms"></div>
                <div style="width:15.2%;background:#c2410c" title="ADB 触控下发 4.0ms"></div>
              </div>
              <div class="lat-legend">
                <span><i style="background:#181a1f"></i>后台抓屏 18.9ms</span>
                <span><i style="background:#1f6f54"></i>目标识别 2.0ms</span>
                <span><i style="background:#b86b24"></i>跑道与决策 1.4ms</span>
                <span><i style="background:#c2410c"></i>触控下发 4.0ms</span>
              </div>
            </div>
          </div>
        </aside>
      </div>
    </section>

    <!-- ==================== P04 PERCEPTION & DATA FLYWHEEL ==================== -->
    <section class="slide stage-draft" id="slide-p04" data-idx="4">
      <div class="slide-head">
        <div class="sh-lead">
          <span class="sh-num">05</span>
          <h2>从 200 帧冷启动到 704 帧：渐进式辅助标注与模型评测</h2>
        </div>
        <div class="sh-sub">多模态初筛、人工定标与小模型批标交替推进，右侧三图分别检验收敛、单类偏科与误判边界</div>
      </div>

      <div class="draft-split p04">
        <div class="draft-panel">
          <div class="draft-head">
            <span class="draft-title">多阶段辅助标注与增量训练流程（v1 → v6）</span>
            <div class="draft-tools">
              <button type="button" class="d-btn" id="hitlFit">重置视图</button>
              <button type="button" class="d-btn" data-focus-slide="slide-p04">展宽画布</button>
            </div>
          </div>
          <div class="mmd-viewport" id="hitlMmdWrap">
            {svgs["hitl_flywheel"]}
          </div>
          <div class="draft-foot">
            <span id="hitlNodeDesc"><strong>点击任意步骤</strong>，查看多模态预筛、人工审核、小模型批标与实机增量微调的完整链路。</span>
          </div>
          <div class="metric-strip">
            <div class="ms-cell"><b>704</b><span>总训练帧</span></div>
            <div class="ms-cell"><b>16</b><span>识别类别</span></div>
            <div class="ms-cell hi"><b>92.6%</b><span>mAP50</span></div>
            <div class="ms-cell"><b>66.4%</b><span>mAP50-95</span></div>
            <div class="ms-cell"><b>94.6%</b><span>查准率</span></div>
            <div class="ms-cell"><b>87.2%</b><span>召回率</span></div>
          </div>
        </div>

        <div class="draft-panel">
          <div class="draft-head">
            <div class="u-tabs" id="p04Tabs">
              <button type="button" class="u-tab on" data-p04="results">整体训练曲线</button>
              <button type="button" class="u-tab" data-p04="pr">各类别 PR 曲线</button>
              <button type="button" class="u-tab" data-p04="cm">混淆矩阵</button>
              <button type="button" class="u-tab" data-p04="val0">验证集预测</button>
              <button type="button" class="u-tab" data-p04="gt">标注样图</button>
            </div>
            <span style="font-size:11.5px;color:var(--sub);white-space:nowrap">滚轮缩放 · 点击全屏</span>
          </div>

          <div class="p04-pane" id="p04MediaPane">
            <div class="metric-stage" id="p04ImgBox" data-zoom-src="assets/metric_v6_results.webp" data-zoom-cap="整体训练收敛曲线（看学习过程稳不稳）">
              <img id="p04Img" src="assets/metric_v6_results.webp" alt="整体训练曲线" />
            </div>
            <div class="metric-note" id="p04Note">
              <strong>看整体学得稳不稳：</strong>横轴是训练轮数（1→73 轮），训练集和验证集误差同步平滑下降、mAP50 在第 58 轮达峰 0.931，说明模型学得很稳，没有死记硬背过拟合。
            </div>
          </div>

          <div class="p04-pane" id="p04GtPane" style="display:none">
            <div class="gt-grid">
              {gt_grid_html}
            </div>
            <div class="metric-note">
              <strong>标注细节：</strong>把熊大自己拆成奔跑、腾空、翻滚三种姿态，并覆盖旋转侧面金币；撞倒大笑等非跑酷画面直接剔除，防止干扰训练。
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- ==================== P05 DECISION BRAIN ==================== -->
    <section class="slide stage-draft" id="slide-p05" data-idx="5">
      <div class="slide-head">
        <div class="sh-lead">
          <span class="sh-num">06</span>
          <h2>复杂局面如何拍板：五级优先级状态机与五组实机对照</h2>
        </div>
        <div class="sh-sub">把“保命优先、道具护道、吃币殿后”写成可追溯的确定性分支，切换局面观察真实路径</div>
      </div>

      <div class="scen-strip" id="p05ScenBar">
        <span class="scen-lbl">选择实机局面</span>
        <div class="u-tabs" style="gap:16px">
          {scenario_tabs_html}
        </div>
      </div>

      <div class="draft-split p05">
        <div class="draft-panel">
          <div class="draft-head">
            <span class="draft-title">五级优先级决策流程（绿：经过判断 · 卡其/红：最终动作）</span>
            <div class="draft-tools">
              <button type="button" class="d-btn" id="decFit">重置视图</button>
              <button type="button" class="d-btn" data-focus-slide="slide-p05">展宽画布</button>
            </div>
          </div>
          <div class="mmd-viewport" id="decMmdWrap">
            {svgs["decision_tree"]}
          </div>
          <div class="draft-foot">
            <span id="decNodeHint">点选上方 5 个真实场景观察高亮路径，也可直接点树中任意节点看细则。</span>
          </div>
        </div>

        <aside class="draft-panel">
          <div class="draft-head">
            <span class="draft-title" id="p05TierTitle">第四级 · 远距提前换道</span>
            <span style="font-size:12px;font-weight:700;color:var(--orange)">对应实机画面</span>
          </div>
          <div class="p05-right-inner">
            <div class="p05-photo-col">
              <div class="p05-photo-box" id="p05ImgBox" data-zoom-src="assets/run_7180_combo_ar.webp" data-zoom-cap="01 海滩老虎接挖掘机连环避让">
                <img id="p05Img" src="assets/run_7180_combo_ar.webp" alt="实机局面图" />
              </div>
              <span style="font-size:11.5px;color:var(--sub);text-align:center">滚轮缩放 · 点击全屏</span>
            </div>
            <div class="p05-detail">
              <div class="p05-act" id="p05Action">提前右切连换两道（左道 → 右道）</div>
              <div class="p05-box">
                <b>现场局面</b>
                <span id="p05Scene">7,180 米海滩木栈道：刚从左道错开右侧老虎，正前方一二道又迎面冲来宽体挖掘机。</span>
              </div>
              <div class="p05-box">
                <b>直觉规则容易踩什么坑？</b>
                <span id="p05Naive">如果只按单个中心点映射障碍，容易把占住两道的宽体挖掘机误算成只挡一条道；且加速俯冲若被当成翻滚锁死换道，就会来不及连续右切两道。</span>
              </div>
              <div class="p05-box ours">
                <b>本系统的处理方式</b>
                <span id="p05Ours">采用边缘侵占跨道判定 + 1 秒翻滚动作时间窗校验：确认宽体挖掘机横压一二道后立刻触发连续右移，从右道安全缝隙稳健穿行。</span>
              </div>
            </div>
          </div>
        </aside>
      </div>
    </section>

    <!-- ==================== P08 CLOSING ==================== -->
    <section class="slide" id="slide-p08" data-idx="6">
      <div class="slide-head">
        <div class="sh-lead">
          <span class="sh-num">07</span>
          <h2>在 10,604 米处停下：已知边界、8,613 米浅海与开源仓库</h2>
        </div>
        <div class="sh-sub">记录当前系统已经做到与尚未覆盖的清晰边界，随后进入现场实机演示</div>
      </div>

      <div class="p08-grid">
        <div class="takeaway-stack">
          <div class="take-card">
            <div class="take-no">01</div>
            <div>
              <h3>辅助标注有效降低数据准备成本</h3>
              <p>借助多模态初筛、人工精修与本地小模型批标，在单人条件下逐步扩充出 704 帧 16 类数据集，验证集 mAP50 达到 92.6%。</p>
            </div>
          </div>
          <div class="take-card">
            <div class="take-no">02</div>
            <div>
              <h3>识别、定位与决策各司其职</h3>
              <p>目标检测负责识别物体与姿态，几何与颜色统计负责定位跑道和场景，状态机负责输出可控动作，在无浅海样本条件下仍可推进至 8,613 米。</p>
            </div>
          </div>
          <div class="take-card">
            <div class="take-no">03</div>
            <div>
              <h3>事故留档配合单元测试控制回归</h3>
              <p>每次运行失败自动保存死前 140 帧画面与日志，修补后固化为 21 项边界测试，逐步将单局实测里程提升至 10,604 米 / 2,071 金币。</p>
            </div>
          </div>
        </div>

        <aside class="next-card">
          <div>
            <span style="font-size:12px;font-weight:700;color:var(--pine)">现有局限与开源计划</span>
            <h3 style="margin-top:3px">尚未覆盖的场景边界与后续扩展方向</h3>
          </div>

          <div class="ocean-callout">
            <div class="ocean-shot">
              <div class="ocean-img-wrap" data-zoom-src="assets/run_8613_ocean_ar.webp" data-zoom-cap="8,613 米浅海实机留影 · 水面无三道标线，木栅栏/飞鱼/浮木尚未入库训练">
                <img src="assets/run_8613_ocean_ar.webp" alt="8613米浅海实机画面" />
              </div>
              <span>8,613 m 浅海实拍<br>滚轮缩放 · 点击全屏</span>
              <button type="button" class="clip-pill full" data-video-src="assets/clip_ocean.mp4" data-video-title="实机双屏 · 7,625 米浅海零样本闯关与碰撞" data-video-cap="左：MuMu 原生实机画面；右：自动切换 ocean 场景并推进，最终因未训练浅海新障碍而撞停">▶ 播放浅海双屏实拍</button>
            </div>
            <div class="next-list">
              <div class="next-row">
                <b>局限一 · 浅海零样本与无标线水面</b>
                <span>虽已实机闯到 8,613 米浅海，但出现频次低、水面无清晰三道分界，且木栅栏、跃鱼与浮木未入库训练——欢迎开源玩家接力标注补全。</span>
              </div>
              <div class="next-row">
                <b>局限二 · 角色皮肤与弯道/极速后段</b>
                <span>熊大本体框目前绑定默认皮肤；7,619 米后的弯曲林荫道与破万米后的极速节奏，仍需增量微调或轻量化时序预测。</span>
              </div>
              <div class="next-row">
                <b>方向三 · GitHub 开源仓库与社区接力</b>
                <span>已整理完整工程仓库（含 YOLO26n 权重、21 项单元测试、ADB 抓屏与采集工具链），欢迎复现与接力扩展浅海标注与 Boss 战预警。</span>
                <div style="margin-top:6px">
                  <a class="repo-pill" href="https://github.com/Singularity-Ye/runner-automation-agent" target="_blank" rel="noopener">GitHub · Singularity-Ye/runner-automation-agent ↗</a>
                </div>
              </div>
            </div>
          </div>

          <div class="cmd-block">
            <span>现场实机置顶演示命令（F6 切换置顶 · F7 双屏录屏 · F8 暂停/继续）</span>
            <pre>python play_bear_run.py --weights weights/bear-run-v6.pt --capture mumu-ipc --topmost</pre>
          </div>

          <div class="thanks-line">
            <div>感谢各位老师与同学聆听</div>
            <a class="repo-pill" href="https://github.com/Singularity-Ye/runner-automation-agent" target="_blank" rel="noopener">开源仓库指引 ↗</a>
          </div>
        </aside>
      </div>
    </section>

  </div>

  <!-- UNIFIED QUIET FOOTER -->
  <footer class="deck-footer">
    <span>熊大快跑 · YOLO + 透视几何 + 状态机</span>
    <div class="foot-nav">
      <button type="button" class="nav-btn" id="prevBtn">← 上一页</button>
      <span id="footCounter" style="min-width:58px;text-align:center">01 / 07</span>
      <button type="button" class="nav-btn" id="nextBtn">下一页 →</button>
    </div>
    <span id="footHint">← / → 翻页 · 悬停右上角或按 M 展开目录</span>
  </footer>
</main>

<!-- ROUTE COMPARISON DETAIL POPOVER MODAL -->
<div class="route-modal" id="routeModal" role="dialog" aria-modal="true">
  <div class="rm-card" id="rmCard">
    <div class="rm-head">
      <div class="rm-head-l">
        <span class="rm-badge" id="rmBadge">路线 01</span>
        <h3 id="rmTitle">模板匹配 + 有限状态机</h3>
      </div>
      <button type="button" class="rm-close" id="rmClose">关闭 (Esc)</button>
    </div>
    <div class="rm-body">
      <div class="rm-media">
        <div class="rm-img-box" id="rmImgBox" data-zoom-src="" data-zoom-cap="">
          <img id="rmImg" alt="技术路线图解" />
        </div>
        <div class="rm-cap" id="rmCap"></div>
      </div>
      <div class="rm-notes">
        <div class="rm-rep" id="rmRep"></div>
        <div class="rm-box">
          <b>核心工作机制</b>
          <p id="rmHow"></p>
        </div>
        <div class="rm-box b-fit">
          <b>最擅长的适用场景</b>
          <p id="rmFit"></p>
        </div>
        <div class="rm-box b-gap">
          <b>在《熊大快跑》中的边界与借鉴</b>
          <p id="rmGap"></p>
        </div>
      </div>
    </div>
  </div>
</div>

<!-- ADB DEEP-DIVE POPOVER MODAL -->
<div class="route-modal" id="adbModal" role="dialog" aria-modal="true">
  <div class="rm-card" style="width:min(1160px, 94vw)">
    <div class="rm-head">
      <div class="rm-head-l">
        <span class="rm-badge">工程专题 · ADB 与后台通道</span>
        <h3>从桌面截屏到后台直连：ADB 调试原理、长按解耦与跨设备想象</h3>
      </div>
      <button type="button" class="rm-close" id="adbClose">关闭 (Esc)</button>
    </div>
    <div class="adb-modal-grid">
      <div class="adb-card">
        <span class="adb-kicker">01 · 我们怎么用 ADB 做后台控制</span>
        <h4>模拟器底层抓屏 + 常驻 ADB 管道</h4>
        <p>早期方案只能截电脑前台窗口、模拟鼠标按键，一跑脚本电脑就干不了别的事。升级后，画面端直连 MuMu 模拟器底层显存接口后台抓屏（约 52 FPS），操作端维持一条<strong>常驻 <code>adb shell</code> 管道</strong>直接注入 <code>input swipe / tap</code>，省去每次重连的 200ms 开销，实现真正后台挂机与置顶悬浮实机演示。</p>
        <div class="adb-code">adb -s 127.0.0.1:16384 shell<br/>input swipe 540 1190 238 1190 145</div>
      </div>

      <div class="adb-card c-amber">
        <span class="adb-kicker">02 · 工程踩坑：为什么荡藤蔓曾短停？</span>
        <h4>同步阻塞长按 → 异步队列 + 时长补偿</h4>
        <p>峡谷荡藤蔓需要持续 578–925ms 的原地长按（<code>input swipe x y x y 925</code>）。如果主循环同步等待这条 ADB 命令执行完才继续读下一帧，预览窗和录屏就会在每根藤蔓上短暂定格近 1 秒。现已把长按迁入<strong>独立异步工作线程</strong>，并按实际按压时长推进下一拍时间戳，节拍精度不变、画面全程 30 FPS 流畅不卡顿。</p>
        <div class="adb-code">worker_queue.put(("HOLD", x, y, 925ms))<br/>next_ref = now + 0.925 + 0.040  # 节拍无漂移</div>
      </div>

      <div class="adb-card c-ink">
        <span class="adb-kicker">03 · 不止于跑酷：ADB 调试的通用未来</span>
        <h4>一套协议打通手机、平板与闲置智能电视</h4>
        <p>ADB 是整个 Android 生态的通用调试接口——不只是模拟器，<strong>家里吃灰的安卓智能电视、机顶盒、旧手机</strong>，只要在设置里打开网络 ADB，局域网一行命令即可让 AI 智能体接管屏幕与遥控器。</p>
        <p><strong>落地方向：</strong>App 自动化 UI 回归测试、老年人无障碍代操作、自动跳过流氓开机广告，或把闲置客厅电视改造成语音驱动的 AI 信息看板与家庭控制屏。</p>
        <div class="adb-code">adb connect 192.168.1.88:5555<br/>adb exec-out screencap -p | AI Agent</div>
      </div>
    </div>
  </div>
</div>

<!-- VIDEO SHOWCASE MODAL -->
<div class="video-modal" id="videoModal" role="dialog" aria-modal="true">
  <div class="vm-card">
    <div class="rm-head">
      <div class="rm-head-l">
        <span class="rm-badge">实机双屏录像</span>
        <h3 id="vmTitle">实机双屏演示</h3>
      </div>
      <button type="button" class="rm-close" id="vmClose">关闭 (Esc)</button>
    </div>
    <div class="vm-body">
      <div class="vm-stage">
        <video id="vmPlayer" controls playsinline loop preload="metadata"></video>
      </div>
      <div class="vm-cap" id="vmCap"></div>
    </div>
  </div>
</div>

<!-- ZOOMABLE LIGHTBOX -->
<div class="lightbox" id="lightbox" role="dialog" aria-modal="true">
  <div class="lb-viewport" id="lbViewport">
    <img id="lbImg" alt="" />
  </div>
  <div class="lb-bar" id="lbBar">
    <span class="lb-cap" id="lbCap"></span>
    <span class="lb-zoom-lbl" id="lbZoomLbl">100%</span>
    <button type="button" class="lb-btn" id="lbReset">复原</button>
    <button type="button" class="lb-btn" id="lbClose">关闭</button>
    <span class="lb-hint">滚轮缩放 · 拖拽平移 · Esc 退出</span>
  </div>
</div>

<script>
{mermaid_js}
</script>
<script>
{picker_js}
</script>
<script>
(function () {{
  const DATA = {data_payload};
  const slides = DATA.slides;
  const slideEls = slides.map(s => document.getElementById("slide-" + s.id));
  const tbSlideNo = document.getElementById("tbSlideNo");
  const tbTitle = document.getElementById("tbTitle");
  const tbProgress = document.getElementById("tbProgress");
  const footCounter = document.getElementById("footCounter");
  const footHint = document.getElementById("footHint");
  const prevBtn = document.getElementById("prevBtn");
  const nextBtn = document.getElementById("nextBtn");

  let currentIdx = 0;

  // 1. Progress Dots
  const dots = slides.map((s, idx) => {{
    const b = document.createElement("button");
    b.type = "button";
    b.className = "prog-dot" + (idx === 0 ? " on" : "");
    b.title = `${{String(idx + 1).padStart(2, "0")}} · ${{s.label}}`;
    b.addEventListener("click", () => goTo(idx));
    tbProgress.appendChild(b);
    return b;
  }});

  // 2. Unified Khaki Staggered Hover Directory
  const picker = window.AOSCasePicker.mount(
    "deckPicker",
    slides,
    () => slides[currentIdx].id,
    id => {{
      const idx = slides.findIndex(s => s.id === id);
      if (idx >= 0) goTo(idx);
    }}
  );

  // 3. Slide Switching
  function goTo(idx) {{
    const clamped = Math.max(0, Math.min(slides.length - 1, idx));
    currentIdx = clamped;
    const meta = slides[clamped];

    slideEls.forEach((el, i) => el.classList.toggle("active", i === clamped));
    dots.forEach((d, i) => d.classList.toggle("on", i === clamped));

    tbSlideNo.textContent = String(clamped + 1).padStart(2, "0");
    tbTitle.textContent = meta.label;
    footCounter.textContent = `${{String(clamped + 1).padStart(2, "0")}} / ${{String(slides.length).padStart(2, "0")}}`;
    prevBtn.disabled = clamped === 0;
    nextBtn.disabled = clamped === slides.length - 1;

    if (meta.id === "p03" || meta.id === "p04" || meta.id === "p05") {{
      footHint.textContent = "图内支持滚轮缩放与左键拖拽 · 点击节点看详情 · ← / → 翻页";
    }} else {{
      footHint.textContent = "← / → 翻页 · 悬停右上角或按 M 展开目录 · 点击图片放大";
    }}

    picker.update();
    if (history.replaceState) history.replaceState(null, "", "#" + meta.id);
  }}

  prevBtn.addEventListener("click", () => goTo(currentIdx - 1));
  nextBtn.addEventListener("click", () => goTo(currentIdx + 1));

  document.addEventListener("keydown", e => {{
    if (document.getElementById("lightbox").classList.contains("open")) {{
      if (e.key === "Escape") closeLightbox();
      return;
    }}
    if (document.getElementById("adbModal").classList.contains("open")) {{
      if (e.key === "Escape") closeAdbModal();
      return;
    }}
    if (document.getElementById("videoModal").classList.contains("open")) {{
      if (e.key === "Escape") closeVideoModal();
      return;
    }}
    if (document.getElementById("routeModal").classList.contains("open")) {{
      if (e.key === "Escape") closeRouteModal();
      return;
    }}
    if (/INPUT|SELECT|TEXTAREA/.test((document.activeElement && document.activeElement.tagName) || "")) return;
    if (e.key === "ArrowRight" || e.key === "PageDown") {{
      e.preventDefault(); goTo(currentIdx + 1);
    }} else if (e.key === "ArrowLeft" || e.key === "PageUp") {{
      e.preventDefault(); goTo(currentIdx - 1);
    }} else if (e.key === "Home") {{
      e.preventDefault(); goTo(0);
    }} else if (e.key === "End") {{
      e.preventDefault(); goTo(slides.length - 1);
    }}
  }});

  // 4. Canvas Focus Toggle (展宽画布) on P03–P05
  document.querySelectorAll("[data-focus-slide]").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const s = document.getElementById(btn.dataset.focusSlide);
      if (!s) return;
      const focused = s.classList.toggle("canvas-focus");
      btn.classList.toggle("on", focused);
      btn.textContent = focused ? "恢复完整页" : "展宽画布";
    }});
  }});

  // 5. Zoomable & Draggable Lightbox (Mouse Wheel Zoom + Drag Pan + Double-Click Reset)
  const lb = document.getElementById("lightbox");
  const lbViewport = document.getElementById("lbViewport");
  const lbImg = document.getElementById("lbImg");
  const lbCap = document.getElementById("lbCap");
  const lbZoomLbl = document.getElementById("lbZoomLbl");
  let lbScale = 1, lbTx = 0, lbTy = 0;
  let lbDrag = false, lbMoved = 0, lbLastX = 0, lbLastY = 0;

  function applyLbTransform() {{
    lbImg.style.transform = `translate(${{lbTx.toFixed(1)}}px, ${{lbTy.toFixed(1)}}px) scale(${{lbScale.toFixed(3)}})`;
    lbZoomLbl.textContent = `${{Math.round(lbScale * 100)}}%`;
  }}
  function resetLb() {{ lbScale = 1; lbTx = 0; lbTy = 0; applyLbTransform(); }}

  function openLightbox(src, cap) {{
    if (!src) return;
    lbImg.src = src;
    lbCap.textContent = cap || "";
    resetLb();
    lb.classList.add("open");
  }}
  function closeLightbox() {{ lb.classList.remove("open"); }}

  document.getElementById("lbReset").addEventListener("click", e => {{ e.stopPropagation(); resetLb(); }});
  document.getElementById("lbClose").addEventListener("click", e => {{ e.stopPropagation(); closeLightbox(); }});
  document.getElementById("lbBar").addEventListener("click", e => e.stopPropagation());

  lbViewport.addEventListener("wheel", e => {{
    if (!lb.classList.contains("open")) return;
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.18 : 0.85;
    const next = Math.max(0.6, Math.min(5.0, lbScale * factor));
    const ratio = next / lbScale;
    const cx = e.clientX - window.innerWidth / 2;
    const cy = e.clientY - window.innerHeight / 2;
    lbTx = cx - (cx - lbTx) * ratio;
    lbTy = cy - (cy - lbTy) * ratio;
    lbScale = next;
    applyLbTransform();
  }}, {{ passive: false }});

  lbViewport.addEventListener("pointerdown", e => {{
    if (e.button !== 0) return;
    lbDrag = true; lbMoved = 0; lbLastX = e.clientX; lbLastY = e.clientY;
    lbViewport.classList.add("dragging");
  }});
  window.addEventListener("pointermove", e => {{
    if (!lbDrag) return;
    const dx = e.clientX - lbLastX;
    const dy = e.clientY - lbLastY;
    lbLastX = e.clientX; lbLastY = e.clientY;
    lbMoved += Math.hypot(dx, dy);
    lbTx += dx; lbTy += dy;
    applyLbTransform();
  }});
  window.addEventListener("pointerup", () => {{
    if (!lbDrag) return;
    lbDrag = false;
    lbViewport.classList.remove("dragging");
  }});
  lbViewport.addEventListener("dblclick", e => {{ e.stopPropagation(); resetLb(); }});
  lbViewport.addEventListener("click", e => {{
    if (lbMoved > 5) return;
    // Close on clean click when not zoomed in, or clicking outside image bounds
    const rect = lbImg.getBoundingClientRect();
    const inside = e.clientX >= rect.left && e.clientX <= rect.right && e.clientY >= rect.top && e.clientY <= rect.bottom;
    if (!inside || lbScale <= 1.02) closeLightbox();
  }});

  // 5b. Universal Inline Wheel-Zoom + Left-Drag Pan on ALL image previews
  const inlineZoomControllers = new WeakMap();
  function mountInlineZoom(box) {{
    const img = box.querySelector("img");
    if (!img) return;
    box.classList.add("iz-host");

    const hud = document.createElement("div");
    hud.className = "zoom-hud";
    hud.innerHTML = `<span class="zoom-hud-lbl">滚轮缩放</span><button type="button" class="zoom-hud-btn zoom-hud-reset">重置</button><button type="button" class="zoom-hud-btn zoom-hud-full">全屏</button>`;
    box.appendChild(hud);

    const lbl = hud.querySelector(".zoom-hud-lbl");
    const resetBtn = hud.querySelector(".zoom-hud-reset");
    const fullBtn = hud.querySelector(".zoom-hud-full");

    let sc = 1, tx = 0, ty = 0;
    let dragging = false, moved = 0, lx = 0, ly = 0;

    function apply() {{
      img.style.transform = sc <= 1.001
        ? ""
        : `translate(${{tx.toFixed(1)}}px, ${{ty.toFixed(1)}}px) scale(${{sc.toFixed(3)}})`;
      box.classList.toggle("iz-zoomed", sc > 1.01);
      lbl.textContent = sc > 1.01 ? `${{Math.round(sc * 100)}}%` : "滚轮缩放";
    }}
    function reset() {{ sc = 1; tx = 0; ty = 0; apply(); }}

    box.addEventListener("wheel", e => {{
      if (!box.getAttribute("data-zoom-src") || img.style.display === "none") return;
      e.preventDefault();
      e.stopPropagation();
      const rect = box.getBoundingClientRect();
      const factor = e.deltaY < 0 ? 1.18 : 0.85;
      const next = Math.max(1.0, Math.min(4.5, sc * factor));
      if (next <= 1.01) {{ reset(); return; }}
      const ratio = next / sc;
      const cx = e.clientX - (rect.left + rect.width / 2);
      const cy = e.clientY - (rect.top + rect.height / 2);
      tx = cx - (cx - tx) * ratio;
      ty = cy - (cy - ty) * ratio;
      sc = next;
      apply();
    }}, {{ passive: false }});

    box.addEventListener("pointerdown", e => {{
      if (e.button !== 0 || e.target.closest(".zoom-hud")) return;
      if (sc <= 1.01) return;
      dragging = true; moved = 0; lx = e.clientX; ly = e.clientY;
      box.classList.add("iz-dragging");
      e.preventDefault();
    }});
    window.addEventListener("pointermove", e => {{
      if (!dragging) return;
      const dx = e.clientX - lx, dy = e.clientY - ly;
      lx = e.clientX; ly = e.clientY;
      moved += Math.hypot(dx, dy);
      tx += dx; ty += dy;
      apply();
    }});
    window.addEventListener("pointerup", () => {{
      if (!dragging) return;
      dragging = false;
      box.classList.remove("iz-dragging");
      if (moved > 5) {{
        box.dataset.izJustDragged = "1";
        setTimeout(() => delete box.dataset.izJustDragged, 60);
      }}
    }});
    box.addEventListener("dblclick", e => {{
      if (e.target.closest(".zoom-hud")) return;
      if (sc > 1.01) {{ e.preventDefault(); e.stopPropagation(); reset(); }}
    }});
    resetBtn.addEventListener("click", e => {{ e.stopPropagation(); reset(); }});
    fullBtn.addEventListener("click", e => {{
      e.stopPropagation();
      const src = box.getAttribute("data-zoom-src");
      if (src) openLightbox(src, box.getAttribute("data-zoom-cap"));
    }});
    hud.addEventListener("click", e => e.stopPropagation());

    inlineZoomControllers.set(box, {{ reset }});
  }}

  function resetInlineZoom(el) {{
    const c = el && inlineZoomControllers.get(el);
    if (c) c.reset();
  }}

  document.querySelectorAll("[data-zoom-src]").forEach(mountInlineZoom);

  document.addEventListener("click", e => {{
    if (e.target.closest(".zoom-hud")) return;
    const box = e.target.closest("[data-zoom-src]");
    if (!box || box.dataset.izJustDragged || box.classList.contains("iz-zoomed")) return;
    openLightbox(box.getAttribute("data-zoom-src"), box.getAttribute("data-zoom-cap"));
  }});

  // 6. P01 Cover Specimen Switcher (default: latest 10,604m split-screen video)
  const coverTabs = document.getElementById("coverTabs");
  const coverImg = document.getElementById("coverImg");
  const coverVideo = document.getElementById("coverVideo");
  const coverCap = document.getElementById("coverCap");
  const coverHint = document.getElementById("coverHint");
  const coverStage = document.getElementById("coverStage");
  mountInlineZoom(coverStage);
  coverTabs.addEventListener("click", e => {{
    const btn = e.target.closest(".u-tab");
    if (!btn) return;
    coverTabs.querySelectorAll(".u-tab").forEach(b => b.classList.toggle("on", b === btn));
    const txt = btn.dataset.ctext;
    coverCap.textContent = txt;
    if (btn.dataset.cvideo) {{
      coverImg.style.display = "none";
      coverVideo.style.display = "block";
      if (btn.dataset.cposter) coverVideo.poster = btn.dataset.cposter;
      if (coverVideo.getAttribute("src") !== btn.dataset.cvideo) {{
        coverVideo.setAttribute("src", btn.dataset.cvideo);
        coverVideo.load();
      }}
      coverVideo.currentTime = 0;
      coverVideo.play().catch(() => {{}});
      resetInlineZoom(coverStage);
      coverStage.classList.add("iz-video-mode");
      coverStage.removeAttribute("data-zoom-src");
      coverStage.style.cursor = "default";
      if (coverHint) coverHint.textContent = "点击播放 / 暂停";
    }} else {{
      if (coverVideo) {{ coverVideo.pause(); coverVideo.style.display = "none"; }}
      coverImg.style.display = "block";
      const src = btn.dataset.cimg;
      coverImg.src = src;
      resetInlineZoom(coverStage);
      coverStage.classList.remove("iz-video-mode");
      coverStage.setAttribute("data-zoom-src", src);
      coverStage.setAttribute("data-zoom-cap", txt);
      coverStage.style.cursor = "zoom-in";
      if (coverHint) coverHint.textContent = "滚轮缩放 · 点击全屏";
    }}
  }});

  // 6b. P02 Route Comparison Hover Sync + Detail Popover Modal
  const routeModal = document.getElementById("routeModal");
  const p02Table = document.getElementById("p02Table");
  const p02Rail = document.getElementById("p02RouteRail");

  function setColHighlight(colIdx) {{
    if (!p02Table || !p02Rail) return;
    p02Table.querySelectorAll("[data-rcol]").forEach(el => {{
      el.classList.toggle("col-hl", colIdx !== null && String(el.dataset.rcol) === String(colIdx));
    }});
    p02Rail.querySelectorAll(".route-card").forEach(c => {{
      c.classList.toggle("is-hl", colIdx !== null && String(c.dataset.rcol) === String(colIdx));
    }});
  }}

  function openRouteModal(key) {{
    const d = DATA.routeModals && DATA.routeModals[key];
    if (!d) return;
    document.getElementById("rmBadge").textContent = d.badge;
    document.getElementById("rmTitle").textContent = d.title;
    document.getElementById("rmRep").textContent = d.rep;
    document.getElementById("rmImg").src = d.img;
    const rmBox = document.getElementById("rmImgBox");
    resetInlineZoom(rmBox);
    rmBox.setAttribute("data-zoom-src", d.img);
    rmBox.setAttribute("data-zoom-cap", `${{d.title}} · ${{d.cap}}`);
    document.getElementById("rmCap").textContent = d.cap;
    document.getElementById("rmHow").textContent = d.how;
    document.getElementById("rmFit").textContent = d.fit;
    document.getElementById("rmGap").textContent = d.gap;
    setColHighlight(d.colIdx);
    routeModal.classList.add("open");
  }}
  function closeRouteModal() {{
    routeModal.classList.remove("open");
    setColHighlight(null);
  }}

  document.getElementById("rmClose").addEventListener("click", closeRouteModal);
  routeModal.addEventListener("click", e => {{
    if (e.target === routeModal) closeRouteModal();
  }});

  if (p02Rail && p02Table) {{
    p02Rail.querySelectorAll(".route-card").forEach(card => {{
      card.addEventListener("mouseenter", () => setColHighlight(card.dataset.rcol));
      card.addEventListener("mouseleave", () => !routeModal.classList.contains("open") && setColHighlight(null));
      card.addEventListener("click", () => openRouteModal(card.dataset.route));
    }});
    p02Table.querySelectorAll("th[data-route]").forEach(th => {{
      th.addEventListener("mouseenter", () => setColHighlight(th.dataset.rcol));
      th.addEventListener("mouseleave", () => !routeModal.classList.contains("open") && setColHighlight(null));
      th.addEventListener("click", () => openRouteModal(th.dataset.route));
    }});
  }}

  // 6c. Highlight Video Modal (P03 vine/ocean proof clips + P07 ocean clip)
  const videoModal = document.getElementById("videoModal");
  const vmPlayer = document.getElementById("vmPlayer");
  const vmTitle = document.getElementById("vmTitle");
  const vmCap = document.getElementById("vmCap");
  function openVideoModal(src, title, cap) {{
    if (!src) return;
    vmTitle.textContent = title || "实机双屏录像";
    vmCap.textContent = cap || "";
    vmPlayer.src = src;
    vmPlayer.currentTime = 0;
    videoModal.classList.add("open");
    vmPlayer.play().catch(() => {{}});
  }}
  function closeVideoModal() {{
    vmPlayer.pause();
    videoModal.classList.remove("open");
  }}
  document.getElementById("vmClose").addEventListener("click", closeVideoModal);
  videoModal.addEventListener("click", e => {{
    if (e.target === videoModal) closeVideoModal();
  }});
  document.addEventListener("click", e => {{
    const vbtn = e.target.closest("[data-video-src]");
    if (vbtn) openVideoModal(vbtn.dataset.videoSrc, vbtn.dataset.videoTitle, vbtn.dataset.videoCap);
  }});

  // 6d. ADB Deep-Dive Popover Modal on Slide 04
  const adbModal = document.getElementById("adbModal");
  function openAdbModal() {{ adbModal.classList.add("open"); }}
  function closeAdbModal() {{ adbModal.classList.remove("open"); }}
  document.getElementById("openAdbModal").addEventListener("click", openAdbModal);
  document.getElementById("adbClose").addEventListener("click", closeAdbModal);
  adbModal.addEventListener("click", e => {{
    if (e.target === adbModal) closeAdbModal();
  }});

  // 7. P03 Architecture Mermaid + Step Trace
  function renderArchNode(nid) {{
    const info = DATA.archNodes[nid] || DATA.archNodes.MUMU;
    document.getElementById("archNodeBadge").textContent = info.layer;
    document.getElementById("archSpecLayer").textContent = info.layer;
    document.getElementById("archSpecTitle").textContent = info.title;
    document.getElementById("archSpecMetric").textContent = info.metric;
    document.getElementById("archSpecMetricSub").textContent = info.metricSub;
    document.getElementById("archSpecRole").textContent = info.role;
    document.getElementById("archSpecIo").textContent = info.io;
  }}

  let archTimer = null;
  function stopArchTrace() {{
    if (archTimer) {{ clearInterval(archTimer); archTimer = null; }}
    document.getElementById("archPlayBtn").textContent = "逐步回放";
  }}

  const archCtrl = window.AOSMermaid.mount(document.getElementById("archMmdWrap"), {{
    onSelect: nid => {{
      stopArchTrace();
      if (nid && DATA.archNodes[nid]) {{
        renderArchNode(nid);
        document.getElementById("archTraceText").innerHTML =
          `<strong>当前聚焦：</strong>${{DATA.archNodes[nid].title}}（蓝边为输入，砖红边为输出）`;
      }} else {{
        document.getElementById("archTraceText").textContent =
          "点击任意模块查看上下游分工，或点右上角「逐步回放」追踪单帧走向。";
      }}
    }}
  }});

  document.getElementById("archFit").addEventListener("click", () => {{
    stopArchTrace();
    if (archCtrl) {{ archCtrl.clearSelection(); archCtrl.fit(); }}
  }});
  document.getElementById("archPlayBtn").addEventListener("click", () => {{
    if (!archCtrl) return;
    if (archTimer) {{ stopArchTrace(); archCtrl.clearSelection(); return; }}
    let step = 0;
    const playStep = () => {{
      const s = DATA.archTrace[step];
      archCtrl.setTrace(s.visited, s.cur, s.edge);
      renderArchNode(s.cur);
      document.getElementById("archTraceText").innerHTML = `<strong>链路回放：</strong>${{s.caption}}`;
      step = (step + 1) % DATA.archTrace.length;
    }};
    document.getElementById("archPlayBtn").textContent = "停止回放";
    playStep();
    archTimer = setInterval(playStep, 1750);
  }});

  // 8. P04 Data Flywheel Mermaid + Metrics Tabs
  const hitlCtrl = window.AOSMermaid.mount(document.getElementById("hitlMmdWrap"), {{
    onSelect: nid => {{
      const box = document.getElementById("hitlNodeDesc");
      if (nid && DATA.hitlNodes[nid]) {{
        const d = DATA.hitlNodes[nid];
        box.innerHTML = `<strong>${{d.title}}（${{d.metric}}）：</strong>${{d.desc}}`;
      }} else {{
        box.innerHTML = `<strong>点击任意步骤</strong>，查看从手工冷启动到 704 帧终版模型的迭代过程。`;
      }}
    }}
  }});
  document.getElementById("hitlFit").addEventListener("click", () => hitlCtrl && (hitlCtrl.clearSelection(), hitlCtrl.fit()));

  const P04_MEDIA = {{
    results: {{
      src: "assets/metric_v6_results.webp",
      cap: "整体训练收敛曲线（看学习过程稳不稳）",
      note: "<strong>看整体学得稳不稳：</strong>横轴是训练轮数（1→73 轮），训练集和验证集误差同步平滑下降、mAP50 在第 58 轮达峰 0.931，说明模型学得很稳，没有死记硬背过拟合。"
    }},
    pr: {{
      src: "assets/metric_v6_pr.webp",
      cap: "16 类 Precision-Recall 曲线（看每个类别是否偏科）",
      note: "<strong>看 16 个类别谁满分、谁偏科：</strong>滑翔翼、宝箱、老虎蛋和土坑均达 0.995，熊大奔跑 0.985、木障 0.972、挖掘机 0.956；仅滚木（0.564）因样本少且常被金币遮挡稍弱。"
    }},
    cm: {{
      src: "assets/metric_v6_cm.webp",
      cap: "16 类验证集混淆矩阵（看有没有把 A 认错成 B）",
      note: "<strong>看有没有认错亲戚：</strong>主对角线越深蓝代表认得越准（几乎全在 0.90–1.00）；仅最右背景列偶有反光被误框成金币，因吃币优先级放最后，绝不影响保命。"
    }},
    val0: {{
      src: "assets/metric_v6_val0.webp",
      cap: "验证集多目标实测预测图（真实画面验框）",
      note: "<strong>真实画面一眼验货：</strong>同一帧里同时出现障碍、密集旋转金币和奔跑熊大时，预测框紧贴轮廓且置信度普遍超过 0.85。"
    }}
  }};

  const p04Tabs = document.getElementById("p04Tabs");
  const p04MediaPane = document.getElementById("p04MediaPane");
  const p04GtPane = document.getElementById("p04GtPane");
  const p04Img = document.getElementById("p04Img");
  const p04ImgBox = document.getElementById("p04ImgBox");
  const p04Note = document.getElementById("p04Note");

  p04Tabs.addEventListener("click", e => {{
    const btn = e.target.closest(".u-tab");
    if (!btn) return;
    p04Tabs.querySelectorAll(".u-tab").forEach(b => b.classList.toggle("on", b === btn));
    const key = btn.dataset.p04;
    if (key === "gt") {{
      p04MediaPane.style.display = "none";
      p04GtPane.style.display = "flex";
    }} else {{
      p04GtPane.style.display = "none";
      p04MediaPane.style.display = "flex";
      const m = P04_MEDIA[key];
      p04Img.src = m.src;
      resetInlineZoom(p04ImgBox);
      p04ImgBox.setAttribute("data-zoom-src", m.src);
      p04ImgBox.setAttribute("data-zoom-cap", m.cap);
      p04Note.innerHTML = m.note;
    }}
  }});

  // 9. P05 Decision Tree Simulator
  const decCtrl = window.AOSMermaid.mount(document.getElementById("decMmdWrap"), {{
    onSelect: nid => {{
      const hint = document.getElementById("decNodeHint");
      if (nid && DATA.decisionNodes[nid]) {{
        const n = DATA.decisionNodes[nid];
        hint.innerHTML = `<strong>${{n.title}}：</strong>${{n.detail}}`;
      }} else {{
        hint.textContent = "点选上方 5 个真实场景观察高亮路径，也可直接点树中任意节点看细则。";
      }}
    }}
  }});

  let activeScenId = DATA.decisionScenarios[0].id;
  function applyScenario(scId) {{
    const sc = DATA.decisionScenarios.find(s => s.id === scId) || DATA.decisionScenarios[0];
    activeScenId = sc.id;
    document.querySelectorAll("#p05ScenBar .u-tab").forEach(b => b.classList.toggle("on", b.dataset.sc === sc.id));
    if (decCtrl) decCtrl.setTrace(sc.visited, sc.cur, sc.edge);

    document.getElementById("p05TierTitle").textContent = sc.tier;
    document.getElementById("p05Img").src = sc.img;
    const p05Box = document.getElementById("p05ImgBox");
    resetInlineZoom(p05Box);
    p05Box.setAttribute("data-zoom-src", sc.img);
    p05Box.setAttribute("data-zoom-cap", `${{sc.label}} · ${{sc.action}}`);
    document.getElementById("p05Action").textContent = sc.action;
    document.getElementById("p05Scene").textContent = sc.scene;
    document.getElementById("p05Naive").textContent = sc.naive;
    document.getElementById("p05Ours").textContent = sc.ours;
    document.getElementById("decNodeHint").innerHTML =
      `<strong>当前推演 [${{sc.label}}]：</strong>松绿为经过的判断层级，卡其与砖红箭头为最终拍板动作。`;
  }}

  document.getElementById("decFit").addEventListener("click", () => {{
    if (!decCtrl) return;
    decCtrl.fit();
    applyScenario(activeScenId);
  }});
  document.getElementById("p05ScenBar").addEventListener("click", e => {{
    const btn = e.target.closest(".u-tab");
    if (btn) applyScenario(btn.dataset.sc);
  }});
  applyScenario(activeScenId);

  // 10. Hash Deep-Link Init
  const hashId = (location.hash || "").replace("#", "").toLowerCase();
  const initIdx = slides.findIndex(s => s.id === hashId);
  goTo(initIdx >= 0 ? initIdx : 0);
}})();
</script>
</body>
</html>
"""

    OUT_HTML.write_text(html, encoding="utf-8")
    size_kb = OUT_HTML.stat().st_size / 1024
    # Verify zero sans-sans-serif bug remains
    bad_font = re.findall(r"sans-sans", html, flags=re.I)
    print(f"[2/3] Built presentation HTML: {OUT_HTML} ({size_kb:.1f} KB) | bad_font={len(bad_font)}")
    print("[3/3] Done!")


if __name__ == "__main__":
    main()
