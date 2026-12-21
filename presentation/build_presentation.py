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
  MUMU["后台直读抓帧<br/>52.7 帧/秒 · 不占桌面"]
  YOLO["目标与姿态识别<br/>YOLO26n · 16 类 · 2.0 ms"]
  HOUGH["透视赛道标定<br/>木板接缝与海滩护栏"]
  HSV["场景与界面识别<br/>森林 / 峡谷 / 浅海 / 结算"]
  BRAIN["状态融合与五级决策脑<br/>校验车道 · 动作门控 · 0.1 ms"]
  ADB["常驻触控管道<br/>滑动 / 560ms 长按摆荡"]
  BBOX["撞车回放与测试<br/>自动留前140帧 · 21项单测"]

  MUMU -->|实时画面| YOLO
  MUMU -->|地面透视| HOUGH
  MUMU -->|色域特征| HSV
  YOLO -->|目标框| BRAIN
  HOUGH -->|三道边界| BRAIN
  HSV -->|场景态| BRAIN
  BRAIN -->|触控指令| ADB
  BRAIN -.->|事故留痕| BBOX
""",
        "config": {
            **DRAFTING_MERMAID_CONFIG,
            "flowchart": {
                "useMaxWidth": False,
                "curve": "basis",
                "nodeSpacing": 26,
                "rankSpacing": 46,
                "padding": 13,
                "diagramPadding": 16,
            },
        },
    },
    "hitl_flywheel": {
        "code": """
flowchart LR
  SEED["1. 种子样本<br/>手工初标核心障碍"]
  HELPER["2. 小模型预标<br/>自动框出熊大与金币"]
  HUMAN["3. 人工精修 114 帧<br/>只删错框与补漏框"]
  V6["4. 扩增至 704 帧训练<br/>+590 伪标签 · mAP50 92.6%"]
  LIVE["5. 实机长跑回流<br/>10,375m 挖掘崩前难例"]

  SEED -->|首批真值| HUMAN
  HELPER -->|批量预检框| HUMAN
  HUMAN -->|精修 + 伪标签合并| V6
  V6 -->|部署实机长跑| LIVE
  LIVE -.->|崩前帧定向回流| HUMAN
""",
        "config": {
            **DRAFTING_MERMAID_CONFIG,
            "flowchart": {
                "useMaxWidth": False,
                "curve": "basis",
                "nodeSpacing": 36,
                "rankSpacing": 36,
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
        "layer": "采集层",
        "title": "后台直读模拟器画面",
        "metric": "52.7 帧/秒",
        "metricSub": "约 18.9 ms / 帧 · 窗口被挡住也能正常读图",
        "role": "直接从模拟器显存通道读取 540×960 竖屏画面，不用截桌面，也不受窗口遮挡或分辨率拉伸影响。",
        "io": "输出原始彩色画面，同步送给目标识别、赛道标定与场景识别三个视觉模块。",
    },
    "YOLO": {
        "layer": "深度感知",
        "title": "YOLO26n 16 类目标与姿态识别",
        "metric": "2.0 ms",
        "metricSub": "单帧 GPU 耗时 · 平均精度 92.6%",
        "role": "一个轻量模型同时认出 9 种障碍物、4 种强力道具（滑翔翼、宝箱、老虎蛋、大蘑菇）、金币，以及熊大自己的奔跑、腾空、翻滚三种姿态。",
        "io": "输出画面里每个物体的位置、类别和置信度。",
    },
    "HOUGH": {
        "layer": "几何标定",
        "title": "透视赛道线与沙滩护栏定位",
        "metric": "0.6 ms",
        "metricSub": "传统视觉几何 · 逐帧自适应校准",
        "role": "靠木栈道上的两条木板接缝（以及海滩段的青蓝色护栏）实时标出左、中、右三条跑道；遇到没有木板接缝的高空吊桥时，自动回退中心锚点防止漂移。",
        "io": "把像素坐标换算成「物体在第几条跑道、离熊大还有多近」。",
    },
    "HSV": {
        "layer": "场景识别",
        "title": "颜色特征识别地形与结算画面",
        "metric": "0.4 ms",
        "metricSub": "零额外深度学习开销",
        "role": "通过画面色域分布区分普通跑酷、峡谷瀑布藤蔓、复活倒计时与结算重开界面，让程序能自己识别关卡切换并自动续跑。",
        "io": "输出当前所处阶段，决定交给常规决策脑还是藤蔓定时摆荡器。",
    },
    "BRAIN": {
        "layer": "状态融合与决策",
        "title": "五级优先级决策大脑",
        "metric": "0.1 ms",
        "metricSub": "纯确定性规则 · 每一步都有据可查",
        "role": "先结合熊大位置和动作时间窗过滤掉误判动作，再按「特殊场景 > 贴脸保命 > 抢强力道具 > 远距预判 > 顺路吃币」逐级拍板。",
        "io": "输出最终动作指令（左、右、跳、滚、长按或保持）以及决策原因。",
    },
    "ADB": {
        "layer": "触控执行",
        "title": "常驻触控管道下发操作",
        "metric": "4.0 ms",
        "metricSub": "省去反复重连开销 · 支持精准长按",
        "role": "保持一条常驻通信通道直接往模拟器发送滑动手势；到了峡谷藤蔓段，自动切换成「按住 560 毫秒、松手 380 毫秒」的定时摆荡节拍。",
        "io": "把决策指令转化为游戏里的真实触控动作。",
    },
    "BBOX": {
        "layer": "复盘闭环",
        "title": "撞车回放与 21 项边界回归测试",
        "metric": "140 帧 + 21 测",
        "metricSub": "每次撞车自动留影 · 0.08 秒全绿验收",
        "role": "程序在内存中持续滚动保存最近 140 帧原图和感知叠加图。一旦撞车立刻打包留证，查明原因修好后写成自动化边界测试，保证改新逻辑不撞回旧坑。",
        "io": "把实机长跑暴露出的边界问题，持续转化为稳定的规则与增量训练样本。",
    },
}

ARCH_TRACE_STEPS = [
    {"visited": [], "cur": "MUMU", "edge": None, "caption": "第 1 步：后台以 52.7 帧/秒无遮挡读取 540×960 游戏画面。"},
    {"visited": ["MUMU"], "cur": "YOLO", "edge": {"src": "MUMU", "dst": "YOLO"}, "caption": "第 2 步：YOLO26n 用 2.0 ms 找出画面中全部障碍、道具、金币和熊大姿态。"},
    {"visited": ["MUMU", "YOLO"], "cur": "HOUGH", "edge": {"src": "MUMU", "dst": "HOUGH"}, "caption": "第 3 步：透视赛道线实时标定左、中、右三道边界，知道每个障碍挡在哪条道。"},
    {"visited": ["MUMU", "YOLO", "HOUGH"], "cur": "BRAIN", "edge": {"src": "YOLO", "dst": "BRAIN"}, "caption": "第 4 步：决策大脑融合目标与车道信息，0.1 ms 内按五级优先级选出最优动作。"},
    {"visited": ["MUMU", "YOLO", "HOUGH", "BRAIN"], "cur": "ADB", "edge": {"src": "BRAIN", "dst": "ADB"}, "caption": "第 5 步：常驻触控管道 4 ms 送出滑动或长按指令，全链路延迟约 26 ms。"},
    {"visited": ["MUMU", "YOLO", "HOUGH", "BRAIN", "ADB"], "cur": "BBOX", "edge": {"src": "BRAIN", "dst": "BBOX"}, "caption": "第 6 步：撞车自动保留前 140 帧双轨回放，问题修好即写入 21 项回归测试。"},
]

HITL_NODES_DATA = {
    "SEED": {
        "title": "1. 种子冷启动",
        "metric": "首批基础障碍",
        "desc": "先手工标出最致命的木障、挖掘机、滚木、土坑与基础道具，快速跑通第一版自动避障。",
    },
    "HELPER": {
        "title": "2. 小模型辅助预标",
        "metric": "省去 80% 重复画框",
        "desc": "用少量样本先训一个轻量预标模型，专门给历史素材自动框出熊大的三种姿态和密密麻麻的金币。",
    },
    "HUMAN": {
        "title": "3. 人工只精修 114 帧",
        "metric": "114 帧高质量真值",
        "desc": "人不再从零画框，只需用快捷键工具快速删错框、补漏掉的侧面旋转金币、剔除熊大倒地废帧。",
    },
    "PSEUDO": {
        "title": "4. 高置信自动扩增",
        "metric": "+590 帧历史画面",
        "desc": "用精修后的模型去跑 590 帧历史素材，筛出高置信预测框合并进训练集，凑齐 704 帧全量数据。",
    },
    "V6": {
        "title": "5. 终版 16 类感知模型",
        "metric": "mAP50 = 0.926",
        "desc": "在本地显卡上收敛至平均精度 92.6%、查准率 94.6%，单帧推理仅 2.0 毫秒。",
    },
    "LIVE": {
        "title": "6. 实机长跑发现新场景",
        "metric": "最远 10,375 米",
        "desc": "让模型自己长跑冲进海滩、弯道林荫、悬索桥和浅海，把实验室静态数据里没见过的疑难帧带回下一轮补标。",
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
        "scene": "7,180 米海滩木栈道：中右道刚错开老虎，正前方一二道又迎面冲来宽体挖掘机。",
        "naive": "旧版把占住一二道的宽体挖掘机误算成只挡中道，且踩加速带俯冲时容易被误锁翻滚态，来不及连续右切两道。",
        "ours": "加入深侧侵占判定与翻滚动作时间窗校验，识别到宽体挖掘机横跨一二道后立刻触发连续右移，从右道安全缝隙稳健穿行。",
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
        "naive": "旧版发现熊大已经在蘑菇道上了，就继续往下走吃币逻辑，结果最后一刻被旁边金币勾走，直接掉进河里。",
        "ours": "只要当前车道近处有大蘑菇，第三级直接锁定车道，屏蔽后面的吃币动作，确保稳稳踩上蘑菇飞跃深河。",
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
        "scene": "5,156 米海滩段：前方三道分别出现老虎与木箱，中道与右道排着一长串闪亮金币。",
        "naive": "如果贪心把吃币优先级抬得太高，极易冲进前方死胡同；反之若一刀切禁吃币，又会错过安全通道里的连串金币。",
        "ours": "吃币逻辑永远排在保命层之后，先确认目标道在安全距离内无致死墙，再优先选金币更密的安全道，避障与收币两不误。",
    },
    {
        "id": "tiger_mount",
        "label": "04 吃到老虎蛋稳居中道",
        "tier": "第一级 · 特殊状态保护锁",
        "action": "开启 2.2 秒无敌稳态巡航",
        "img": "assets/run_6002_beach_ar.webp",
        "visited": ["IN", "T0"],
        "cur": "T0_LOCK",
        "edge": {"src": "T0", "dst": "T0_LOCK"},
        "scene": "熊大刚在中道捡起老虎蛋，瞬间变身骑虎冲锋状态，一路可直接撞飞路障。",
        "naive": "变身瞬间脚下多出一只老虎模型，旧版把它误认成迎面扑来的野虎，导致每次吃完老虎蛋都莫名其妙往左右乱闪。",
        "ours": "记住刚吃老虎蛋的时间，立刻进入 2.2 秒无敌保护锁并优先识别脚下坐骑态，让熊大稳居中道一路清场。",
    },
    {
        "id": "canyon_vine",
        "label": "05 峡谷藤蔓四连穿环过崖",
        "tier": "第一级 · 峡谷四段序列摆荡",
        "action": "四连精确序列（925 / 578 / 868 / 780 ms）",
        "img": "assets/run_4411_vine_ar.webp",
        "visited": ["IN", "T0"],
        "cur": "T0_VINE",
        "edge": {"src": "T0", "dst": "T0_VINE"},
        "scene": "跑出森林踏入无路可走的悬崖深谷，必须连续抓 4 根藤蔓穿金币环荡到对岸石拱门。",
        "naive": "深谷里没有三条跑道也没有常规路障，固定短脉宽容易在最后撞上对岸崖壁，且第 4 根藤前画面易跳出峡谷态。",
        "ours": "颜色特征认出峡谷后自动回放 4 根藤蔓的精准按压与间隔序列，并在第 4 根藤前加入短暂状态桥接，实机稳定穿前 3 个金币环并稳稳落回对岸拱门。",
    },
]

DECISION_NODES_DATA = {
    "IN": {"title": "感知融合输入", "detail": "汇总 16 类目标框、三条跑道边界与当前地形，筛除身后的过期框，算出每条道离最近危险的距离。"},
    "T0": {"title": "第一级 · 特殊场景接管", "detail": "优先处理脱离普通三道跑酷规律的状态：峡谷藤蔓、骑虎无敌、大蘑菇高空飞跃。"},
    "T0_VINE": {"title": "藤蔓定时摆荡", "detail": "不靠人工示教，固定按住 560 毫秒、松手 380 毫秒连续摆荡，实机完整越过深谷。"},
    "T0_LOCK": {"title": "坐骑与腾空保护锁", "detail": "吃老虎蛋后 2.2 秒禁乱换道；踩蘑菇升空防止树叶挡视野时乱滑，看到熊大落地奔跑立即提前解锁。"},
    "T1": {"title": "第二级 · 贴脸保命避障", "detail": "判断当前跑道是否马上要撞墙、撞挖掘机、撞跨道巨石，或已到达起跳与翻滚触发点。"},
    "T1_ACT": {"title": "立即避险动作", "detail": "优先切向安全邻道；从左道跨到右道前先检查中道是否挡路，土坑起跳时机经过实机微调杜绝早跳。"},
    "T15": {"title": "第三级 · 战略道具抢吃", "detail": "按保命收益排序：断崖滑翔翼 > 全屏变金币宝箱 > 无敌老虎蛋 > 高跳大蘑菇，仅在路径安全时去吃。"},
    "T15_ACT": {"title": "安全切道与蘑菇护道", "detail": "已对准近距大蘑菇时直接锁道，防止被旁道诱饵金币勾走而掉进深河。"},
    "T2": {"title": "第四级 · 远距提前换道", "detail": "在挖掘机和扑面野虎还离得较远时就提前避开，留出充裕反应时间。"},
    "T2_ACT": {"title": "同等安全优先吃币道", "detail": "当左右两边一样安全时，不再机械固定往左躲，而是自动挑选金币更多的一侧。"},
    "T4": {"title": "第五级 · 安全走廊吃币", "detail": "最低优先级收益层：只要目标道没有致死障碍，主动对齐整串金币。"},
    "T4_ACT": {"title": "边避障边连吃金币", "detail": "把单局实机金币从早期百来枚提升到 1,811 枚，同时没有增加撞车风险。"},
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
        "img": "assets/run_4411_vine_ar.webp",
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
    {"id": "p01", "group": "项目缘起", "label": "熊大快跑 · 实时视觉自动机", "tag": "概览"},
    {"id": "p02", "group": "项目缘起", "label": "四大流派与视觉解耦状态机", "tag": "路线对比"},
    {"id": "p02b", "group": "项目缘起", "label": "工程选型心法：为什么不走 RL？", "tag": "务实心法"},
    {"id": "p03", "group": "系统拆解", "label": "四层实时链路与耗时拆解", "tag": "系统架构"},
    {"id": "p04", "group": "系统拆解", "label": "704 帧如何练出 16 类视觉模型", "tag": "感知评测"},
    {"id": "p05", "group": "系统拆解", "label": "五级决策大脑实战推演", "tag": "决策推演"},
    {"id": "p06", "group": "实战复盘", "label": "5 次真实撞车与定点排错", "tag": "5 个案例"},
    {"id": "p07", "group": "高光实录", "label": "双屏对照与 8 组实机里程碑", "tag": "8 组实录"},
    {"id": "p08", "group": "总结展望", "label": "工程收获、局限与开源共建", "tag": "总结"},
]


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
            "archNodes": ARCH_NODES_DATA,
            "archTrace": ARCH_TRACE_STEPS,
            "hitlNodes": HITL_NODES_DATA,
            "decisionScenarios": DECISION_SCENARIOS,
            "decisionNodes": DECISION_NODES_DATA,
            "crashCases": CRASH_CASES,
            "galleryItems": GALLERY_ITEMS,
        },
        ensure_ascii=False,
    )

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>熊大快跑 · 实时解耦视觉自动机</title>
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
  transition: transform .15s, box-shadow .15s, background .14s;
}}
.cp-trigger:hover, .case-picker.is-open .cp-trigger {{
  background: var(--khaki-deep); transform: translate(-1px, -1px); box-shadow: 3px 3px 0 var(--ink);
}}
.cp-trigger .cp-bars {{ display: inline-flex; flex-direction: column; gap: 2.5px; width: 11px; }}
.cp-trigger .cp-bars i {{ display: block; height: 1.5px; background: var(--ink); }}
.cp-trigger .cp-cnt {{ font-family: var(--mono); font-size: 11.5px; color: var(--sub); }}
.cp-trigger .cp-txt {{ max-width: 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.cp-trigger .cp-caret {{ font-size: 10px; transition: transform .2s; }}
.case-picker.is-open .cp-trigger .cp-caret {{ transform: rotate(180deg); }}

.cp-menu {{
  position: absolute; top: calc(100% + 9px); right: 0;
  width: min(360px, calc(100vw - 28px)); max-height: calc(100vh - 76px);
  overflow-y: auto; overflow-x: hidden;
  display: flex; flex-direction: column; gap: 6px; padding: 9px 11px 11px;
  background: rgba(247, 246, 242, .94); backdrop-filter: blur(8px);
  border: 1.5px dashed rgba(24, 26, 31, .30); border-radius: 3px;
  z-index: 120; opacity: 0; visibility: hidden; pointer-events: none;
  transition: opacity .15s ease, visibility 0s linear .18s;
}}
.cp-menu:before {{ content: ""; position: absolute; left: -12px; right: -12px; top: -14px; height: 16px; }}
.case-picker.is-open .cp-menu {{
  opacity: 1; visibility: visible; pointer-events: auto;
  transition: opacity .15s ease, visibility 0s;
}}
.cp-grp {{
  display: flex; align-items: center; gap: 7px; padding: 3px 2px 1px;
  font-family: var(--mono); font-size: 11px; font-weight: 700; color: var(--sub);
  opacity: 0; transform: translateX(24px); transition: transform .14s ease, opacity .12s ease;
}}
.cp-grp:before {{ content: ""; width: 11px; height: 1.5px; background: var(--ink); }}
.case-picker.is-open .cp-grp {{
  opacity: 1; transform: translateX(0);
  transition: transform .36s cubic-bezier(.22, 1.26, .36, 1) calc(var(--i, 0) * 32ms), opacity .2s ease calc(var(--i, 0) * 32ms);
}}
.cp-item {{
  width: 100%; text-align: left; cursor: pointer;
  display: grid; grid-template-columns: 26px 1fr auto; align-items: baseline; gap: 8px;
  padding: 8px 10px; background: var(--pure); border: 1.35px solid var(--ink); border-radius: 2px;
  box-shadow: 2.5px 2.5px 0 rgba(24, 26, 31, .14); color: var(--ink); font-size: 13px;
  opacity: 0; transform: translateX(40px) rotate(1.3deg); pointer-events: none;
}}
.case-picker.is-open .cp-item {{
  opacity: 1; transform: translateX(0) rotate(0deg); pointer-events: auto;
  transition: transform .42s cubic-bezier(.22, 1.32, .36, 1) calc(var(--i, 0) * 34ms), opacity .22s ease calc(var(--i, 0) * 34ms), background .12s;
}}
.case-picker.is-open .cp-item:hover {{ background: var(--paper); transform: translate(-1px, -1px); box-shadow: 3.5px 3.5px 0 var(--ink); }}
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
  opacity: 0; transform: translateX(20px);
}}
.case-picker.is-open .cp-foot {{
  opacity: 1; transform: translateX(0);
  transition: transform .36s cubic-bezier(.22, 1.25, .36, 1) calc(var(--i, 0) * 32ms), opacity .2s ease calc(var(--i, 0) * 32ms);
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
  display: grid; grid-template-columns: 0.76fr 1.74fr; gap: clamp(14px, 1.5vw, 24px); align-items: stretch;
}}
.origin-card {{
  background: var(--pure); border: 1.5px solid var(--ink); border-radius: 3px;
  box-shadow: 3.5px 3.5px 0 var(--ink); padding: clamp(16px, 1.8vh, 24px) clamp(18px, 1.5vw, 24px);
  display: flex; flex-direction: column; justify-content: space-between; gap: 12px;
}}
.origin-card h3 {{ font-size: clamp(17px, 1.25vw, 22px); font-weight: 800; color: var(--ink); }}
.origin-card p {{ font-size: clamp(12.5px, 0.9vw, 15.5px); line-height: 1.65; color: var(--text); }}
.chal-list {{ display: flex; flex-direction: column; gap: 9px; }}
.chal-item {{
  padding: 10px 12px; background: var(--paper); border: 1px solid var(--rule);
  border-left: 4px solid var(--amber); border-radius: 2px;
}}
.chal-item b {{ display: block; font-size: clamp(12.5px, 0.88vw, 15px); color: var(--ink); margin-bottom: 2px; }}
.chal-item span {{ font-size: clamp(11.5px, 0.82vw, 14px); color: var(--text); line-height: 1.5; }}

.p02-right {{ display: flex; flex-direction: column; justify-content: space-between; gap: 14px; min-height: 0; }}
.cmp-wrap {{
  background: var(--pure); border: 1.5px solid var(--ink); border-radius: 3px;
  box-shadow: 3.5px 3.5px 0 var(--ink); overflow: hidden;
}}
.lc-table {{ width: 100%; border-collapse: collapse; font-size: clamp(11.5px, 0.8vw, 14px); }}
.lc-table th, .lc-table td {{
  padding: clamp(8px, 1.05vh, 13px) clamp(9px, 0.82vw, 13px);
  border-bottom: 1px solid var(--rule); text-align: left; vertical-align: top; line-height: 1.46;
}}
.lc-table th {{ background: var(--khaki); border-bottom: 1.5px solid var(--ink); font-weight: 800; color: var(--ink); }}
.lc-table th.col-ours {{ background: #dceee6; color: var(--pine); }}
.lc-table td.col-dim {{ font-weight: 700; color: var(--ink); width: 88px; white-space: nowrap; background: var(--paper); }}
.lc-table td.col-ours {{ background: rgba(31, 111, 84, .06); font-weight: 600; color: var(--ink); }}
.lc-table tr:last-child td {{ border-bottom: 0; }}

.principle-band {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }}
.princ-card {{
  background: var(--pure); border: 1.4px solid var(--ink); border-radius: 3px;
  padding: clamp(11px, 1.25vh, 16px) clamp(13px, 1.1vw, 18px); border-top: 4px solid var(--pine);
}}
.princ-card.b2 {{ border-top-color: var(--amber); }}
.princ-card.b3 {{ border-top-color: var(--brick); }}
.princ-card b {{ display: block; font-size: clamp(13px, 0.92vw, 16px); margin-bottom: 4px; color: var(--ink); }}
.princ-card p {{ font-size: clamp(11.5px, 0.82vw, 14px); color: var(--text); line-height: 1.52; }}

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
  display: flex; flex-direction: column; gap: 5px; min-height: 0; cursor: zoom-in;
}}
.ocean-shot img {{
  width: 100%; flex: 1; min-height: 0; object-fit: contain;
  border: 1.4px solid var(--ink); border-radius: 2px; background: #14161a;
  transition: transform .15s;
}}
.ocean-shot:hover img {{ transform: scale(1.02); }}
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

/* ==================== ZOOMABLE & DRAGGABLE LIGHTBOX ==================== */
.lightbox {{
  position: fixed; inset: 0; z-index: 200;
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
  max-width: 88vw; max-height: 82vh; object-fit: contain;
  border: 2px solid #ffffff; background: #111; box-shadow: 0 20px 60px rgba(0,0,0,.55);
  transform-origin: center center; will-change: transform;
  pointer-events: none;
}}
.lb-bar {{
  position: fixed; bottom: 20px; left: 50%; transform: translateX(-50%); z-index: 210;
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
      <span class="tb-title" id="tbTitle">熊大快跑 · 实时视觉自动机</span>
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
            <div class="cover-tag">计算机视觉课程实践项目</div>
            <h1 class="cover-title">熊大快跑<br/><em>实时解耦视觉自动机</em></h1>
            <p class="cover-desc">
              用轻量视觉模型看懂障碍、道具与熊大姿态，靠几何透视线标定左中右三条跑道，再交给一套清晰可查的分级决策规则——单局自主奔跑突破 <strong>10,375 米</strong>，并在未纳入海洋训练样本的情况下冲进 8,613 米浅海关卡。
            </p>
          </div>

          <div class="kpi-quad">
            <div class="kpi-card k-pine">
              <div class="kpi-val">10,375 m</div>
              <div class="kpi-lbl">实机最高自主里程</div>
              <div class="kpi-sub">跨过森林、四连藤蔓峡谷、海滩与弯道林荫</div>
            </div>
            <div class="kpi-card k-pine">
              <div class="kpi-val">8,613 m</div>
              <div class="kpi-lbl">零海洋训练闯入浅海</div>
              <div class="kpi-sub">视觉语义与赛道几何解耦带来的跨地形泛化</div>
            </div>
            <div class="kpi-card k-amber">
              <div class="kpi-val">2.0 ms</div>
              <div class="kpi-lbl">单帧视觉识别耗时</div>
              <div class="kpi-sub">704 帧 16 类 mAP50 达 92.6% · 后台 52.7 帧/秒</div>
            </div>
            <div class="kpi-card k-amber">
              <div class="kpi-val">1,811 枚</div>
              <div class="kpi-lbl">单局最高实机金币</div>
              <div class="kpi-sub">保命优先的前提下顺路收割金币串</div>
            </div>
          </div>
        </div>

        <aside class="cover-right">
          <div class="specimen-head">
            <span style="font-size:12.5px;font-weight:700;color:var(--sub);white-space:nowrap">实机视角</span>
            <div class="u-tabs" id="coverTabs" style="gap:14px">
              <button type="button" class="u-tab on" data-cimg="assets/run_10375_ar.webp" data-ctext="10,354 米 · 破万米实时识别框与透视赛道线">10,375m 破万</button>
              <button type="button" class="u-tab" data-cimg="assets/run_8613_ocean_ar.webp" data-ctext="8,613 米 · 自主闯入浅海关卡（1,010 金币）">8,613m 浅海</button>
              <button type="button" class="u-tab" data-cimg="assets/run_7619_curve_ar.webp" data-ctext="7,619 米 · 穿越弯曲森林林荫跑道">7,619m 弯道</button>
            </div>
          </div>
          <div class="specimen-stage" id="coverStage" data-zoom-src="assets/run_10375_ar.webp" data-zoom-cap="10,354 米 · 破万米实时识别框与透视赛道线">
            <img id="coverImg" src="assets/run_10375_ar.webp" alt="熊大快跑破万米实机视觉画面" />
          </div>
          <div class="specimen-cap">
            <span id="coverCap">10,354 米 · 破万米实时识别框与透视赛道线</span>
            <b>点击放大</b>
          </div>
        </aside>
      </div>
    </section>

    <!-- ==================== P02 ROUTE COMPARISON ==================== -->
    <section class="slide" id="slide-p02" data-idx="1">
      <div class="slide-head">
        <div class="sh-lead">
          <span class="sh-num">02</span>
          <h2>为什么不直接端到端，而要做「视觉解耦状态机」？</h2>
        </div>
        <div class="sh-sub">横向对比游戏自动化四大技术流派：我们承接了传统状态机的白盒可控，用唯一 YOLO + 透视几何突破 3D 跑酷瓶颈</div>
      </div>

      <div class="p02-grid">
        <div class="origin-card">
          <div>
            <span style="font-size:12px;font-weight:700;color:var(--pine)">灵感起点</span>
            <h3 style="margin-top:5px">B 站《地铁跑酷》整图模式识别原型</h3>
            <p style="margin-top:9px">
              最初参考的方案非常直接：截下整张游戏画面喂给图像分类网络，直接输出「左、右、跳、滚」四个按键。这套做法搭建极快，但在《熊大快跑》里很快撞上了三道墙：
            </p>
          </div>
          <div class="chal-list">
            <div class="chal-item">
              <b>地形切换太剧烈</b>
              <span>一局里会先后经过森林木板、悬崖滑翔、瀑布藤蔓、阳光沙滩和浅海，画面底色一换，靠整图纹理分类的网络很容易失灵。</span>
            </div>
            <div class="chal-item">
              <b>复合障碍讲究先后顺序</b>
              <span>横切过来的挖掘机、跨两道巨石、河边大蘑菇和旁道金币同时出现时，单帧分类很难说清「先保命还是先吃道具」。</span>
            </div>
            <div class="chal-item">
              <b>撞车后无从下手修改</b>
              <span>整图黑盒撞上路障后，分不清是没认出障碍还是算错了车道，只能不断补数据重训，现场演示太看运气。</span>
            </div>
          </div>
        </div>

        <div class="p02-right">
          <div class="cmp-wrap">
            <table class="lc-table">
              <thead>
                <tr>
                  <th>维度</th>
                  <th>模板匹配 + 状态机</th>
                  <th>整图模式识别</th>
                  <th>端到端强化学习</th>
                  <th class="col-ours">本方案 · 视觉解耦状态机</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td class="col-dim">3D 视觉适应</td>
                  <td>认固定贴图，3D 缩放旋转易失效</td>
                  <td>强依赖背景，换海滩或肤色易崩</td>
                  <td>4,000m 峡谷与浅海太稀有难泛化</td>
                  <td class="col-ours">唯一 YOLO 认 3D 物体，零样本进浅海</td>
                </tr>
                <tr>
                  <td class="col-dim">数据成本</td>
                  <td>免训练，但需手截大量 UI 模板</td>
                  <td>需数千帧人工示范，换图要重录</td>
                  <td>实机 25 FPS 训千万帧需连跑数天</td>
                  <td class="col-ours">704 帧 16 类即达 92.6% 精度</td>
                </tr>
                <tr>
                  <td class="col-dim">可解释排错</td>
                  <td>状态机白盒可控，排错快</td>
                  <td>只出按键概率，撞车原因难查</td>
                  <td>黑盒调奖励像盲盒，重训易遗忘</td>
                  <td class="col-ours">沿用状态机白盒 + 140 帧黑匣子定位</td>
                </tr>
                <tr>
                  <td class="col-dim">空间定位</td>
                  <td>擅长 2D 固定按钮与静态界面</td>
                  <td>无显式左中右车道概念</td>
                  <td>空间位置隐式混在黑盒权重里</td>
                  <td class="col-ours">透视青线把 2D 框精确映射成三道</td>
                </tr>
                <tr>
                  <td class="col-dim">特殊关卡</td>
                  <td>擅长定时流程，不善高速避障</td>
                  <td>无法处理四连藤蔓与无敌计时</td>
                  <td>稀疏奖励极难学出四连藤蔓节拍</td>
                  <td class="col-ours">状态机直接接管四连摆荡与骑虎无敌</td>
                </tr>
              </tbody>
            </table>
          </div>

          <div class="principle-band">
            <div class="princ-card">
              <b>继承状态机基因 · 白盒可控</b>
              <p>与 MAA 等脚本同源：关卡状态机 + 五级仲裁树 + 21 项单测，保底线且可分钟级定点排错。</p>
            </div>
            <div class="princ-card b2">
              <b>升级感知 · 唯一 YOLO 破 3D 瓶颈</b>
              <p>用 1 个 5.2 MB 目标检测模型取代模板匹配（2.0 ms）；整图场景仍用 &lt;0.2 ms 颜色统计。</p>
            </div>
            <div class="princ-card b3">
              <b>补齐桥梁 · 透视几何 + 可接混合 RL</b>
              <p>透视三道线与延迟拟合把检测框连上状态机；未来可在安全盾之上接入轻量 RL 优化高阶收益。</p>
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
          <h2>工程选型心法：为什么坚决不走端到端强化学习？</h2>
        </div>
        <div class="sh-sub">目标可以定得远大，但技术选型要算清「沉没成本」——从三条路线取舍与世界模型看务实第一性原理</div>
      </div>

      <div class="phil-grid">
        <div class="phil-left">
          <div class="thesis-banner">
            <b>可以“先定高目标再降要求”，但强化学习是一条几乎无法回头的单行道</b>
            <p>
              做工程最怕把「听起来酷」当成「值得做」。端到端强化学习还没跑出第一米，就得先砸大量心血解决闭源模拟器多开加速、奖励塑形和数天算力；一旦在稀有关卡卡死，前期代码和权重几乎无法迁移回规则体系——<strong>与其在不可逆的高门槛里空转，不如一开始就实事求是，选投入产出比最高的解耦路线。</strong>
            </p>
          </div>

          <div class="phil-stack">
            <div class="phil-card c-brick">
              <div class="phil-idx">×</div>
              <div>
                <h3>为什么坚决放弃端到端强化学习？</h3>
                <p>闭源手游锁死 25 FPS 无法百倍加速，4,000 米峡谷藤蔓与 8,000 米浅海又极度稀疏，硬训属于低胜率赌博；且撞车后黑盒不可定点修补，风险与回报严重失衡。</p>
              </div>
            </div>
            <div class="phil-card c-pine">
              <div class="phil-idx">✓</div>
              <div>
                <h3>与「模板匹配 + 状态机」的契合：守住白盒底线</h3>
                <p>完全认同传统脚本的白盒状态机哲学——每修一次翻车都能沉淀成 1 行明确逻辑 + 1 项自动化回归测试，零返工浪费，稳扎稳打把里程推上 10,375 米。</p>
              </div>
            </div>
            <div class="phil-card c-amber">
              <div class="phil-idx">↑</div>
              <div>
                <h3>比「整图 CNN 刷题」更进一步：精准分工</h3>
                <p>不让神经网络死记背景像素“背答案”，只把 1 个 5.2 MB 的轻量 YOLO 用在最擅长的 3D 物体与姿态识别上，再用透视几何接通三车道，把有限算力花在刀刃上。</p>
              </div>
            </div>
          </div>
        </div>

        <aside class="phil-right">
          <div class="analogy-card">
            <div>
              <div class="analogy-kicker">跨界印证 · 顶会前沿同样奉行务实主义</div>
              <h3>连 World Labs 世界模型（Atlas），本质也是「绕开死胡同，把关键一环打穿」</h3>
            </div>

            <div class="analogy-steps">
              <div class="an-step">
                <b>1. 同样卡在数据与物理边界</b>
                <span>高质量 3D 资产极度稀缺；而早期基于单点 360° 全景图的场景生成只有单个光心，永远看不见物体背面与遮挡死角，拉成 3D 高斯泼溅一动视角就露馅。</span>
              </div>
              <div class="an-step">
                <b>2. 务实破局：用海量 2D 视角解决 3D 难题</b>
                <span>World Labs 并没有硬造天文数字的 3D 数据集，而是直指第一性原理（<em>Views are all you need</em>）——先用海量 2D 视频练出多视角几何一致的“补拍能力”，再顺水推舟输出不穿帮的 3DGS。</span>
              </div>
              <div class="an-step s-pine">
                <b>3. 回到《熊大快跑》：成果永远比“原理显高大上”更重要</b>
                <span>什么条件干什么事：不迷信听着最玄乎的端到端黑盒，而是看清痛点——用 <strong>YOLO 破 3D 识别 + 透视破车道 + 状态机破可控性</strong>，用最克制的架构交付最扎实的破万米实机成果。</span>
              </div>
            </div>

            <div class="phil-verdict">
              一句话总结：<em>先用最务实的架构把硬核结果稳稳攥在手里</em>，再按需在安全盾之上从容叠加混合强化学习。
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
          <h2>四层实时控制链路与单帧耗时拆解</h2>
        </div>
        <div class="sh-sub">点击图中任意模块查看职责与耗时 · 滚轮缩放拖拽 · 可逐步回放单帧流向</div>
      </div>

      <div class="draft-split p03">
        <div class="draft-panel">
          <div class="draft-head">
            <span class="draft-title">实时闭环架构（从抓帧到触控约 26 ms）</span>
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
              <div class="insp-kicker" id="archSpecLayer">当前选中模块</div>
              <h3 class="insp-title" id="archSpecTitle">后台直读模拟器画面</h3>
            </div>
            <div class="insp-metric">
              <strong id="archSpecMetric">52.7 帧/秒</strong>
              <span id="archSpecMetricSub">约 18.9 ms / 帧 · 窗口被挡住也能正常读图</span>
            </div>
            <div class="insp-sec">
              <h4>负责解决什么问题</h4>
              <p id="archSpecRole">直接从模拟器显存通道读取 540×960 竖屏画面，不用截桌面，也不受窗口遮挡或分辨率拉伸影响。</p>
            </div>
            <div class="insp-sec">
              <h4>上下游衔接</h4>
              <p id="archSpecIo">输出原始彩色画面，同步送给目标识别、赛道标定与场景识别三个视觉模块。</p>
            </div>

            <div class="lat-wrap">
              <div class="lat-top">
                <span>单帧耗时拆解（实测稳态 25–35 Hz）</span>
                <span style="color:var(--orange)">合计约 26.3 ms</span>
              </div>
              <div class="lat-bar">
                <div style="width:71.8%;background:#181a1f" title="后台抓帧 18.9ms"></div>
                <div style="width:7.6%;background:#1f6f54" title="YOLO26n 识别 2.0ms"></div>
                <div style="width:5.4%;background:#b86b24" title="赛道标定与决策 1.4ms"></div>
                <div style="width:15.2%;background:#c2410c" title="触控指令下发 4.0ms"></div>
              </div>
              <div class="lat-legend">
                <span><i style="background:#181a1f"></i>后台抓帧 18.9ms</span>
                <span><i style="background:#1f6f54"></i>目标识别 2.0ms</span>
                <span><i style="background:#b86b24"></i>几何与决策 1.4ms</span>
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
          <h2>只靠人工精修 114 帧，怎么滚出 704 帧 16 类视觉模型？</h2>
        </div>
        <div class="sh-sub">小模型先预标、人工只改错漏、高置信样本自动扩增 · 右侧查看训练评测与真值样图</div>
      </div>

      <div class="draft-split p04">
        <div class="draft-panel">
          <div class="draft-head">
            <span class="draft-title">半自动标注与难例回流闭环</span>
            <div class="draft-tools">
              <button type="button" class="d-btn" id="hitlFit">重置视图</button>
              <button type="button" class="d-btn" data-focus-slide="slide-p04">展宽画布</button>
            </div>
          </div>
          <div class="mmd-viewport" id="hitlMmdWrap">
            {svgs["hitl_flywheel"]}
          </div>
          <div class="draft-foot">
            <span id="hitlNodeDesc"><strong>点击任意步骤</strong>，查看从手工冷启动到 704 帧终版模型的迭代过程。</span>
          </div>
          <div class="metric-strip">
            <div class="ms-cell"><b>704</b><span>总训练帧</span></div>
            <div class="ms-cell"><b>16</b><span>识别类别</span></div>
            <div class="ms-cell hi"><b>92.6%</b><span>mAP50</span></div>
            <div class="ms-cell"><b>72.8%</b><span>mAP50-95</span></div>
            <div class="ms-cell"><b>94.6%</b><span>查准率</span></div>
            <div class="ms-cell"><b>87.2%</b><span>召回率</span></div>
          </div>
        </div>

        <div class="draft-panel">
          <div class="draft-head">
            <div class="u-tabs" id="p04Tabs">
              <button type="button" class="u-tab on" data-p04="results">训练曲线</button>
              <button type="button" class="u-tab" data-p04="pr">PR 曲线</button>
              <button type="button" class="u-tab" data-p04="cm">混淆矩阵</button>
              <button type="button" class="u-tab" data-p04="val0">验证集预测</button>
              <button type="button" class="u-tab" data-p04="gt">标注样图</button>
            </div>
            <span style="font-size:11.5px;color:var(--sub);white-space:nowrap">点击放大</span>
          </div>

          <div class="p04-pane" id="p04MediaPane">
            <div class="metric-stage" id="p04ImgBox" data-zoom-src="assets/metric_v6_results.webp" data-zoom-cap="YOLO26n 16 类训练与验证曲线">
              <img id="p04Img" src="assets/metric_v6_results.webp" alt="训练曲线" />
            </div>
            <div class="metric-note" id="p04Note">
              <strong>训练收敛平稳：</strong>定位误差与分类误差单调下降，验证集 mAP50 在 704 帧 16 类上稳定达到 92.6%，查准率 94.6%。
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
          <h2>五级决策大脑：遇到复杂局面怎么拍板？</h2>
        </div>
        <div class="sh-sub">切换下方 5 个真实局面，左侧树自动高亮决策路径，右侧对照实机画面讲解取舍</div>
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
            <span class="draft-title">五级优先级仲裁树（绿：经过层级 · 卡其/砖红：最终动作）</span>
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
              <span style="font-size:11.5px;color:var(--sub);text-align:center">点击截图放大</span>
            </div>
            <div class="p05-detail">
              <div class="p05-act" id="p05Action">提前右移避让（中道 → 右道）</div>
              <div class="p05-box">
                <b>现场局面</b>
                <span id="p05Scene">熊大在中道踩上加速带俯冲，左侧挖掘机正高速横切过来，右道有一串安全金币。</span>
              </div>
              <div class="p05-box">
                <b>简单规则为什么会撞车？</b>
                <span id="p05Naive">旧版看到熊大加速俯冲的姿势，误以为他正在翻滚，直接锁死了换道功能，眼睁睁撞上挖掘机。</span>
              </div>
              <div class="p05-box ours">
                <b>现在的处理方式</b>
                <span id="p05Ours">加上动作时间窗校验：只有程序刚发出「下滑」指令的 1 秒内才相信翻滚姿态。解除误锁后立刻提前右切，躲开挖掘机同时收走整串金币。</span>
              </div>
            </div>
          </div>
        </aside>
      </div>
    </section>

    <!-- ==================== P06 SINGLE-SCREEN CRASH CASE STAGE ==================== -->
    <section class="slide" id="slide-p06" data-idx="6">
      <div class="slide-head">
        <div class="sh-lead">
          <span class="sh-num">07</span>
          <h2>撞车回放与定点排错：5 次真实翻车怎么变成稳定里程？</h2>
        </div>
        <div class="sh-sub">每次撞车自动保留前 140 帧原图与叠加图 · 点击左侧切换 5 个代表案例（快捷键 1–5）</div>
      </div>

      <div class="p06-stage">
        <nav class="case-rail" id="p06Rail" aria-label="撞车复盘案例">
          {p06_rail_html}
          <div class="rail-foot">
            <b>21 / 21 边界测试全通过</b>
            每修完一次实机翻车，都固化成自动化测试，确保改新功能不撞回旧坑。
          </div>
        </nav>

        <article class="p06-viewer">
          <div class="p06-media">
            <div class="p06-img-box" id="p06ImgBox" data-zoom-src="assets/run_7180_combo_ar.webp" data-zoom-cap="7,180 米海滩实机留影">
              <img id="p06Img" src="assets/run_7180_combo_ar.webp" alt="撞车案例截图" />
            </div>
            <div class="p06-cap" id="p06Cap">崩前实机留影 · 加速俯冲特效被标为翻滚（0.93），左侧挖掘机正高速横切</div>
          </div>

          <div class="p06-copy">
            <div>
              <div class="p06-badges">
                <span class="p06-no" id="p06No">案例 01</span>
                <span class="p06-tag" id="p06Tag">姿态误锁</span>
              </div>
              <h3 id="p06Title" style="margin-top:8px">踩加速带压低身姿被当成翻滚，眼睁睁撞上挖掘机</h3>
            </div>

            <div class="p06-steps">
              <div class="p06-step">
                <b>1. 当时发生了什么</b>
                <p id="p06What">接连两局死在完全相同的画面：熊大在中道踩中地面加速带往前俯冲，左侧挖掘机高速切入，程序直到撞上都没换道。</p>
              </div>
              <div class="p06-step s-why">
                <b>2. 为什么会撞上</b>
                <p id="p06Why">踩加速带时熊大会自动压低身体，识别模型以为他在做翻滚动作，旧逻辑直接锁死了换道功能，把提前避险挡在了门外。</p>
              </div>
              <div class="p06-step s-fix">
                <b>3. 怎么修改</b>
                <p id="p06Fix">给翻滚姿态加上时间窗校验：只有程序刚发出「下滑」指令的 1 秒内，才相信画面里的翻滚框；否则立刻解除误锁，提前切去右道避险吃币。</p>
              </div>
              <div class="p06-step s-res">
                <b>4. 验证结果</b>
                <p id="p06Res">已写入自动化边界测试，加速带遇突进挖掘机稳定提前绕行。</p>
              </div>
            </div>
          </div>
        </article>
      </div>
    </section>

    <!-- ==================== P07 SINGLE-SCREEN GALLERY + FILMSTRIP ==================== -->
    <section class="slide" id="slide-p07" data-idx="7">
      <div class="slide-head">
        <div class="sh-lead">
          <span class="sh-num">08</span>
          <h2>实机高光实录：双屏同步对照与 8 组关键里程碑</h2>
        </div>
        <div class="sh-sub">点击底部胶片缩略图切换不同关卡瞬间 · 支持「实机原图 / 感知叠加」即时对照</div>
      </div>

      <div class="p07-wrap">
        <div class="p07-main">
          <!-- Mode A: Split Screen View (auto-switches to native video silently if assets/demo_split.mp4 exists) -->
          <div class="native-video-stage" id="p07VideoStage">
            <video id="demoVideo" controls playsinline preload="metadata" src="assets/demo_split.mp4"></video>
          </div>

          <div class="p07-split-view" id="p07SplitView">
            <div class="split-frame" data-zoom-src="assets/run_10375_raw.webp" data-zoom-cap="左屏 · 模拟器原始奔跑画面（10,354 米 · 1,543 币）">
              <img src="assets/run_10375_raw.webp" alt="模拟器原始画面" />
              <span class="split-lbl">模拟器原始画面（10,354 米 · 1,543 币）</span>
            </div>
            <div class="split-frame" data-zoom-src="assets/run_10375_ar.webp" data-zoom-cap="右屏 · 实时目标框、透视赛道线与决策状态（10,354 米）">
              <img src="assets/run_10375_ar.webp" alt="实时视觉感知画面" />
              <span class="split-lbl">实时目标识别 + 透视三道线</span>
            </div>
            <div class="split-copy">
              <div>
                <span class="p06-tag" style="display:inline-block">破万米双屏对照</span>
                <h3 style="margin-top:8px">10,375 米 · 1,543 金币：左侧原生画面，右侧实时感知与决策</h3>
              </div>
              <p>左边是模拟器原始奔跑画面，右上角破万里程与金币 100% 清晰无遮挡；右边同步叠出识别框、严丝合缝的青色透视三道线与顶栏动作状态，每一帧看见了什么、为什么这么动一目了然。</p>
              <div class="split-pts">
                <div class="split-pt">后台显存直读 52.7 帧/秒，模拟器放到后台也不影响识别</div>
                <div class="split-pt">状态栏外置在游戏画面上方，右上角破万分数 100% 无遮挡</div>
                <div class="split-pt">点击下方 7 个里程碑缩略图，可逐个查看不同地形的完整无遮挡定格</div>
              </div>
            </div>
          </div>

          <!-- Mode B: Single Milestone View -->
          <div class="p07-single-view" id="p07SingleView" hidden>
            <div class="p07-single-img" id="p07SingleBox" data-zoom-src="" data-zoom-cap="">
              <img id="p07SingleImg" alt="里程碑画面" />
            </div>
            <div class="p07-single-copy">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap">
                <span class="p06-tag" id="p07SingleBadge">单局里程峰值</span>
                <div class="u-tabs" id="p07SingleTabs">
                  <button type="button" class="u-tab on" data-smode="primary" id="p07TabA">实机原图</button>
                  <button type="button" class="u-tab" data-smode="alt" id="p07TabB">感知叠加</button>
                </div>
              </div>
              <div class="p07-mile-big" id="p07SingleMile">10,375 m</div>
              <h3 id="p07SingleTitle">跨过森林、峡谷、海滩与弯道，一举冲破 10,375 米</h3>
              <p id="p07SingleDesc"></p>
              <div style="font-size:12.5px;color:var(--sub)">点击左侧实机画面可全屏放大核验右上角分数与识别框。</div>
            </div>
          </div>
        </div>

        <nav class="filmstrip" id="p07Strip" aria-label="里程碑胶片切换">
          {p07_strip_html}
        </nav>
      </div>
    </section>

    <!-- ==================== P08 CLOSING ==================== -->
    <section class="slide" id="slide-p08" data-idx="8">
      <div class="slide-head">
        <div class="sh-lead">
          <span class="sh-num">09</span>
          <h2>实践收获、已知局限与开源共建方向</h2>
        </div>
        <div class="sh-sub">坦诚呈现当前版本的边界与缺口，欢迎开源社区一起把浅海与更远赛道补全</div>
      </div>

      <div class="p08-grid">
        <div class="takeaway-stack">
          <div class="take-card">
            <div class="take-no">01</div>
            <div>
              <h3>用小模型帮人干粗活，把人工花在刀刃上</h3>
              <p>面对 16 类目标和旋转金币，用轻模型先预标、人只精修 114 帧关键画面，再自动扩增到 704 帧，一个人也能快速训出 92.6% 精度的识别底座。</p>
            </div>
          </div>
          <div class="take-card">
            <div class="take-no">02</div>
            <div>
              <h3>视觉、几何与规则各司其职，比黑盒更耐打</h3>
              <p>深度学习专注认物体，几何线条负责定跑道，分级规则负责保命与吃币。拆开之后不仅推理只要 2 毫秒，面对没训练过的浅海地形也能稳健泛化。</p>
            </div>
          </div>
          <div class="take-card">
            <div class="take-no">03</div>
            <div>
              <h3>每次撞车留 140 帧证据，修完立刻写测试</h3>
              <p>把实机长跑里撞出来的连环夹击、河边金币陷阱、跨道巨石和边道透视偏差全部沉淀成 21 项边界测试，让系统一路稳步冲破 10,375 米大关。</p>
            </div>
          </div>
        </div>

        <aside class="next-card">
          <div>
            <span style="font-size:12px;font-weight:700;color:var(--pine)">开源计划 · 局限与接力方向</span>
            <h3 style="margin-top:3px">尚未攻克的浅海海域与开源共建邀请</h3>
          </div>

          <div class="ocean-callout">
            <div class="ocean-shot" data-zoom-src="assets/run_8613_ocean_ar.webp" data-zoom-cap="8,613 米浅海实机留影 · 水面无三道标线，木栅栏/飞鱼/浮木尚未入库训练（点击可放大）">
              <img src="assets/run_8613_ocean_ar.webp" alt="8613米浅海实机画面" />
              <span>8,613 m 浅海实拍<br>点击放大查看缺口</span>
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
                <b>方向三 · Boss 战预警与社区开源复现</b>
                <span>项目即将整理开源（含全部检测权重、21 项单测与采集工具链），方便社区扩展光头强 Boss 投掷物预警与更多角色适配。</span>
              </div>
            </div>
          </div>

          <div class="cmd-block">
            <span>现场实机启动命令</span>
            <pre>python play_bear_run.py --weights weights/bear-run-v6.pt --capture mumu-ipc</pre>
          </div>

          <div class="thanks-line">
            <div>感谢各位老师与同学聆听</div>
            <em>项目即将开源 · 欢迎提问与实机检验</em>
          </div>
        </aside>
      </div>
    </section>

  </div>

  <!-- UNIFIED QUIET FOOTER -->
  <footer class="deck-footer">
    <span>熊大快跑 · 实时解耦视觉自动机</span>
    <div class="foot-nav">
      <button type="button" class="nav-btn" id="prevBtn">← 上一页</button>
      <span id="footCounter" style="min-width:58px;text-align:center">01 / 09</span>
      <button type="button" class="nav-btn" id="nextBtn">下一页 →</button>
    </div>
    <span id="footHint">← / → 翻页 · 悬停右上角或按 M 展开目录</span>
  </footer>
</main>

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
    }} else if (meta.id === "p06") {{
      footHint.textContent = "点击左侧或按数字键 1–5 切换案例 · 点击截图放大 · ← / → 翻页";
    }} else if (meta.id === "p07") {{
      footHint.textContent = "点击底部胶片切换 8 组实机里程碑 · 点击画面放大 · ← / → 翻页";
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
    if (/INPUT|SELECT|TEXTAREA/.test((document.activeElement && document.activeElement.tagName) || "")) return;
    if (e.key === "ArrowRight" || e.key === "PageDown") {{
      e.preventDefault(); goTo(currentIdx + 1);
    }} else if (e.key === "ArrowLeft" || e.key === "PageUp") {{
      e.preventDefault(); goTo(currentIdx - 1);
    }} else if (e.key === "Home") {{
      e.preventDefault(); goTo(0);
    }} else if (e.key === "End") {{
      e.preventDefault(); goTo(slides.length - 1);
    }} else if (slides[currentIdx].id === "p06" && e.key >= "1" && e.key <= "5") {{
      selectCrashCase(Number(e.key) - 1);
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

  document.addEventListener("click", e => {{
    const box = e.target.closest("[data-zoom-src]");
    if (box) openLightbox(box.getAttribute("data-zoom-src"), box.getAttribute("data-zoom-cap"));
  }});

  // 6. P01 Cover Specimen Switcher
  const coverTabs = document.getElementById("coverTabs");
  const coverImg = document.getElementById("coverImg");
  const coverCap = document.getElementById("coverCap");
  const coverStage = document.getElementById("coverStage");
  coverTabs.addEventListener("click", e => {{
    const btn = e.target.closest(".u-tab");
    if (!btn) return;
    coverTabs.querySelectorAll(".u-tab").forEach(b => b.classList.toggle("on", b === btn));
    const src = btn.dataset.cimg;
    const txt = btn.dataset.ctext;
    coverImg.src = src;
    coverCap.textContent = txt;
    coverStage.setAttribute("data-zoom-src", src);
    coverStage.setAttribute("data-zoom-cap", txt);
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
      cap: "YOLO26n 16 类训练与验证曲线",
      note: "<strong>训练收敛平稳：</strong>定位误差与分类误差单调下降，验证集 mAP50 在 704 帧 16 类上稳定达到 92.6%，查准率 94.6%。"
    }},
    pr: {{
      src: "assets/metric_v6_pr.webp",
      cap: "16 类 Precision-Recall 曲线（总体 mAP50 = 92.6%）",
      note: "<strong>关键目标接近满分：</strong>滑翔翼、宝箱、老虎蛋和土坑均达 0.995，熊大奔跑 0.985、腾空 0.977、木障 0.972、挖掘机 0.956。"
    }},
    cm: {{
      src: "assets/metric_v6_cm.webp",
      cap: "16 类验证集混淆矩阵",
      note: "<strong>分类边界清晰：</strong>极少数滚木漏检源于滚木被前方一串金币挡住，已在决策层通过安全起跳余量兜底。"
    }},
    val0: {{
      src: "assets/metric_v6_val0.webp",
      cap: "验证集多目标实测预测图",
      note: "<strong>复杂画面稳健检出：</strong>同一帧里同时出现障碍、密集旋转金币和奔跑熊大时，识别框紧贴轮廓且置信度普遍超过 0.85。"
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
    document.getElementById("p05ImgBox").setAttribute("data-zoom-src", sc.img);
    document.getElementById("p05ImgBox").setAttribute("data-zoom-cap", `${{sc.label}} · ${{sc.action}}`);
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

  // 10. P06 Single-Screen Crash Case Switcher
  function selectCrashCase(idx) {{
    const c = DATA.crashCases[idx] || DATA.crashCases[0];
    document.querySelectorAll("#p06Rail .case-rail-btn").forEach((b, i) => b.classList.toggle("on", i === idx));
    document.getElementById("p06Img").src = c.img;
    document.getElementById("p06ImgBox").setAttribute("data-zoom-src", c.img);
    document.getElementById("p06ImgBox").setAttribute("data-zoom-cap", c.cap);
    document.getElementById("p06Cap").textContent = c.cap;
    document.getElementById("p06No").textContent = `案例 ${{c.no}}`;
    document.getElementById("p06Tag").textContent = c.tag;
    document.getElementById("p06Title").textContent = c.title;
    document.getElementById("p06What").textContent = c.what;
    document.getElementById("p06Why").textContent = c.why;
    document.getElementById("p06Fix").textContent = c.fix;
    document.getElementById("p06Res").textContent = c.result;
  }}
  document.getElementById("p06Rail").addEventListener("click", e => {{
    const btn = e.target.closest(".case-rail-btn");
    if (btn) selectCrashCase(Number(btn.dataset.cidx));
  }});

  // 11. P07 Single-Screen Gallery + Filmstrip + Silent Video Detection
  let videoReady = false;
  const demoVideo = document.getElementById("demoVideo");
  const p07VideoStage = document.getElementById("p07VideoStage");
  const p07SplitView = document.getElementById("p07SplitView");
  const p07SingleView = document.getElementById("p07SingleView");

  let activeGalIdx = 0;
  let activeGalMode = "primary";

  function renderGalleryItem(idx, mode) {{
    activeGalIdx = idx;
    const item = DATA.galleryItems[idx] || DATA.galleryItems[0];
    document.querySelectorAll("#p07Strip .film-btn").forEach((b, i) => b.classList.toggle("on", i === idx));

    if (item.kind === "split") {{
      p07SingleView.hidden = true;
      if (videoReady) {{
        p07SplitView.hidden = true;
        p07VideoStage.classList.add("ready");
      }} else {{
        p07VideoStage.classList.remove("ready");
        p07SplitView.hidden = false;
      }}
      return;
    }}

    p07SplitView.hidden = true;
    p07VideoStage.classList.remove("ready");
    p07SingleView.hidden = false;

    activeGalMode = mode || "primary";
    const src = activeGalMode === "alt" ? item.alt : item.primary;
    document.getElementById("p07SingleImg").src = src;
    document.getElementById("p07SingleBox").setAttribute("data-zoom-src", src);
    document.getElementById("p07SingleBox").setAttribute("data-zoom-cap", `${{item.mile}} · ${{item.title}}`);
    document.getElementById("p07SingleBadge").textContent = item.badge;
    document.getElementById("p07SingleMile").textContent = item.mile;
    document.getElementById("p07SingleTitle").textContent = item.title;
    document.getElementById("p07SingleDesc").textContent = item.desc;

    const tabA = document.getElementById("p07TabA");
    const tabB = document.getElementById("p07TabB");
    tabA.textContent = item.primaryLbl;
    tabB.textContent = item.altLbl;
    tabA.classList.toggle("on", activeGalMode === "primary");
    tabB.classList.toggle("on", activeGalMode === "alt");
  }}

  document.getElementById("p07Strip").addEventListener("click", e => {{
    const btn = e.target.closest(".film-btn");
    if (btn) renderGalleryItem(Number(btn.dataset.gidx), "primary");
  }});
  document.getElementById("p07SingleTabs").addEventListener("click", e => {{
    const btn = e.target.closest(".u-tab");
    if (btn) renderGalleryItem(activeGalIdx, btn.dataset.smode);
  }});

  if (demoVideo) {{
    demoVideo.addEventListener("loadedmetadata", () => {{
      videoReady = true;
      if (DATA.galleryItems[activeGalIdx].kind === "split") renderGalleryItem(activeGalIdx);
    }});
  }}

  // 12. Hash Deep-Link Init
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
