# 跑酷自动化：当前架构与开发入口

更新：2026-10-27。本文描述当前代码，不代表已实现稳定托管。

## 从哪里开始读

浏览器实跑入口是 `play_subway_surfers_sandbox.py`，批处理只是启动器。
入口负责组装组件、运行循环、手动操作优先、日志和界面生命周期；业务决策在
`src/runner_agent/decision/`。模型训练与游戏实跑是两条独立流程，实跑不会在线更新权重。

```mermaid
flowchart LR
    B[浏览器工作进程] -->|画布与同帧游戏状态| L[实跑循环]
    L --> D[YOLO 检测与跟踪]
    D -->|ObstacleEntity 列表| E[决策引擎]
    L -->|采集时间与可用状态| E
    E -->|DecisionResult| L
    L -->|动作| B
    L -->|派发结果 acknowledge| E
    L --> H[HUD 与现场日志]
```

原始游戏窗口与 HUD 各自呈现画面。HUD 的检测框属于模型输出，不是游戏碰撞盒。
`sent=True` 只表示控制调用已派发，不能证明人物完成了动作。

## 决策层职责与状态归属

| 文件 / 组件 | 负责什么 | 持有什么状态 |
| --- | --- | --- |
| `models.py` | `DecisionConfig` 参数、`DecisionResult` 输出契约 | 无运行状态 |
| `perspective.py` / `PerspectiveMapper` | 轨道投影、车道与跨道占据 | 几何校准与有效期 |
| `obstacle_geometry.py` / `ObstacleGeometry` | 障碍落道、截断侧车修正、背景墙与路外框过滤、斜坡重复框消歧 | 共享 mapper 引用，不保存目标历史 |
| `tracking.py` / `EncounterMemory`、`Approach` | 事件身份、有限时长记忆、接近趋势与离场估计 | 目标观测、采样窗口、已处理标记 |
| `risk.py` / `LaneRiskEstimator` | 三道风险、致命障碍保持、TTC 与目标道安全性 | 平滑风险、危险保持截止时间 |
| `timing.py` / `ActionTiming` | 障碍是否进入动作窗口 | 单次评估上下文，不跨帧存储 |
| `roof.py` / `RoofPlanner` | 独立的车顶支撑、断档与落脚面评估 | 上次世界位置采样、已派发起跳的边缘 ID |
| `movement.py` / `MovementEstimator` | 区分地面/车顶视角、高空飞行与下降，报告场景切换 | 阶段与上次人物高度 |
| `subway.py` / `SubwayDecisionEngine` | 按顺序组织评估、选择动作、接受派发回执 | 玩家车道估计、动作锁、待确认提案、相机运动参考 |

组件依赖方向：引擎调用几何、记忆、风险与时机组件；这些组件不反向导入引擎，
也不读取浏览器、调用 YOLO、派发输入或绘制 HUD。风险评估返回 `LaneRisk`，不自行选择动作。

`evaluate()` 的顺序：

1. 拒绝过期帧；校正玩家车道并识别运动场景。高空独立处理，落地清理旧状态后更新几何。
2. 筛选和分配目标，更新事件记忆，补充有界的漏检预测。
3. 计算三道风险、预计碰撞时间和安全窗口。
4. `_select_action()` 按固定优先级选择动作。

高空由运动场景模块独立处理。地面动作优先级：变道状态确认 → 可用的车顶状态评估 → 走廊确认 → 致命障碍安全变道 → 跳/滚锁 → 横栏处理 → 保持。
横向锁只禁止再次左右；目标道已确认时可处理跳/滑。详情见 [飞行与动作锁](flight-and-action-locks-20261027.md)。
车顶反馈不可用时，保持原有地面优先级与阈值。

`acknowledge()` 只接受本次引擎提出的同一个提案，成功派发后才更新动作锁与处理标记。
`reset()` 丢弃旧局目标记忆、风险、提案与动作锁。入口在进入新局、恢复采集和切换托管时调用它。

## 不同运行方式的边界

| 路径 | 采集与反馈 | 控制 |
| --- | --- | --- |
| 浏览器实跑 | `capture/browser_worker.py` 包装 `playwright_browser.py`；画布、时间戳、人物与相机状态 | 游戏控制接口，不占物理键鼠 |
| 桌面 / AR | `capture/screen.py`；屏幕 ROI，无法自动取得浏览器内部人物状态 | `control/keyboard.py` 物理按键 |
| CLI 单图预测 | 模型预测和 `src/runner_agent/policy.py` 的早期静态建议 | 不执行完整时序托管 |

`policy.py` 是 CLI 单图演示使用的旧策略，**不是实跑决策入口**；当前保留其接口，避免破坏 CLI。
浏览器内部状态是此游戏适配器的辅助反馈，桌面模式和其他游戏不能默认具备这些数据。
迁移游戏应先提供采集、类别语义、几何与状态适配，再校准策略。

`browser_worker.py` 负责进程隔离、超时与帧新鲜度，`playwright_browser.py` 负责页面绑定、
画布读取与游戏接口。刷新后重新绑定属于采集层问题，应在这一层处理。

## 修改问题时改哪里

| 问题 | 首选入口 |
| --- | --- |
| 识别漏检、类别错误 | 数据和 `perception/detector.py`，先保存原始失败帧 |
| 障碍被分错道、路外框当成障碍 | `perspective.py` / `obstacle_geometry.py` |
| 短时漏检后失忆、目标重复处理 | `tracking.py` |
| 目标道看似空但实际危险 | `risk.py`，结合 TTC 与记忆检查 |
| 跳/滑过早或过晚 | `timing.py` 和 `models.py` 参数，先核对框与接近趋势 |
| 动作优先级或不必要变道 | `subway.py::_select_action()` |
| 画面冻结、刷新失联、调用卡住 | `capture/`，不要给策略加补丁 |
| 显示、日志、手动控制 | `ui/` 与实跑入口 |

车顶断档第一版通过独立的 `roof.py` 消费浏览器支撑面观测，向动作选择提供结论。
它是状态辅助，不能把地面列车框直接当成车顶可通行面的证明。
实现状态、试验记录与纯视觉限制见 [车顶支撑面说明](roof-support-20261027.md)。

## 验证与已知技术债

- `tests/test_decision.py`、`test_temporal_decision.py`：安全变道、动作确认、时序与状态回归。
- `tests/test_action_timing.py`：真实早滑现场的离线回放，包含相机投影。
- `tests/test_decision_contract.py`：保存重构前 `719cbed` 的历史摘要，并用其非记忆场景基准核对三种派发反馈各 1,200 帧。记忆策略有意改变的部分由真实现场及状态不变量验收。基准文件在 `tests/fixtures/decision-contract.json`。
- 后续确认时间校准通过显式历史参数保留上述契约，新的默认行为以现场回放验证；见 [连续实跑复盘](live-review-20261027.md)。
- 走廊出口的危险记忆与路径释放修复见 [侧道释放记录](corridor-release-20261027.md)。
- 采集、浏览器重绑定、工作进程与 HUD 测试仍独立保留。

```powershell
.venv-gpu\Scripts\python.exe -m unittest discover -s tests
```

行为摘要一致和单测通过不等于游戏实测稳定，也不意味着此前已知误判被修复。
若以后有意改变策略，先增加具体场景验收，再审核更新摘要，不能仅为通过测试刷新基准。

仍有技术债：实跑入口集中了证据落盘与 UI 编排；引擎仍组织筛选和漏检补偿流程；
多种运行入口存在相近的生命周期代码。本次优先拆开决策职责，未建立新的通用框架，
未改动未提交的启动器或其他窗口的测试文件。后续应在出现具体重复需求时抽取，避免并行实现。

兼容入口 `runner_agent.DecisionConfig/DecisionResult` 和
`runner_agent.decision.subway.DecisionConfig/DecisionResult` 保留；
`_Approach`、`_approaches` 等旧测试诊断入口暂时保留，新代码使用 `tracking` 组件。
