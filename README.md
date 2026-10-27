# 跑酷自动化通用框架

目标是复用同一条视觉自动化工程链路，支持《地铁跑酷》《熊出没之熊大快跑》等不同跑酷游戏。共用代码负责数据检查、模型训练和画面推理；每款游戏分别配置标注数据、训练权重、画面采集方式和动作映射。

## 本地训练说明

`train` 会在本机执行训练。默认从 Ultralytics 的 `yolo11n.pt` 通用预训练权重开始，再用指定游戏的本地标注数据微调，产出该游戏自己的模型权重。首次使用默认权重时，Ultralytics 可能需要下载初始权重；若要完全离线训练，可用 `--model` 指向本地已有权重文件。

这不是“一个权重直接通吃所有游戏”：可复用的是训练、推理、采集和控制框架；不同游戏的画面、障碍物类别和动作时机可能不同，通常需要各自微调模型和策略。

## 开发架构入口

模块职责、状态归属、运行数据流与修改定位见 [当前架构说明](docs/architecture.md)。
浏览器实跑使用 `decision/subway.py` 组织几何、目标记忆、风险评估和动作时机；
`policy.py` 仅用于 CLI 单图建议。架构整理与避障效果改进分别验收。
车顶第一版使用浏览器支撑面反馈，尚未完成正常跑局验收，详见 [车顶支撑面说明](docs/roof-support-20261027.md)。

## Windows AR 目镜运行

优先复用已有 Python 环境；缺少桌面依赖时执行 `python -m pip install -e ".[desktop,tracking]"`。
浏览器模式另需 `.[browser,tracking]` 和 Playwright Chromium。当前批处理优先选项目 `.venv`，其次 `C:\Python313\python.exe`，最后 PATH 中的 Python。

```powershell
.\run_ar_mask.bat --check-runtime
.\run_ar_mask.bat --no-autopilot --max-frames 3
.\run_ar_mask.bat
.\run_ar_mask.bat --resnip
```

已保存的 ROI 会直接使用，不再等待终端输入。没有 ROI 或指定 `--resnip` 时打开鼠标框选器。
默认从中道启动，按键开启前留出 3 秒切回游戏并激活焦点；已有跑局可用 `--initial-lane left/center/right` 指定初始位置。
F8 开关自动控制，F9 重新框选，ESC 退出；`--no-autopilot` 全程不发送游戏按键。
批处理强制 UTF-8、保留真实退出码，错误时输出原因，不执行阻塞的 `pause`。

## 决策与控制约束

- 变道目标威胁值必须 `< 0.40`。2026-10-27 经用户确认：具有可靠跟踪、地面状态和接近趋势的远处列车按预计碰撞时间判断；安全窗口包括两次变道耗时、画面延迟与余量。不确定或即将碰撞的列车仍禁止进入。
- 两侧封闭而中道没有致命障碍时禁止横向动作；不会根据障碍布局直接修改玩家车道。
- 列车只触发安全变道；无路可走时明确报告需人工干预。游戏没有接入刹车动作，`NOOP` 不代表刹车。
- `evaluate()` 只提出动作；调用控制器后必须调用 `acknowledge(decision, sent)`。冷却拒发不会改变车道或进入腾空状态。已派发也不等于游戏实际完成了动作。
- 不同动作使用独立触发窗口，取消原来的 `y > 0.90` 忽略规则；利用近几帧的屏幕运动补偿采集/推理延迟，并限制补偿幅度。同一近距障碍成功处理后不重复触发。
- 默认列车/跳跃/翻滚触发位置为 `0.45/0.68/0.68`，集中定义在 `DecisionConfig`。这些是待实机校准的起点，不是测得的碰撞边界；近距事件关联也不能保证密集同类障碍的永久身份一致。

**位置反馈限制**：当前 14 类检测权重没有人物或金币类别。桌面模式仍基于已派发指令估计车道，不能自动确认被障碍顶回。
引擎支持 `evaluate(..., observed_lane=0/1/2)`，或带有 `character/player/boy` 类别的人物检测来校正实际位置；没有这些观测时不会伪造“车道自愈”。暂停后人工变道或重开跑局，应重新启动并指定正确初始车道。

```powershell
python -m unittest discover -s tests -v
```

测试覆盖安全变道组合、走廊锁定、禁止跳火车、威胁平滑、动作确认、近距事件去重及 Windows 启动器。
自检脚本先预热模型，浏览器启动阶段仅聚焦、不点击开跑；明确开跑后等待引擎 Running 状态再计时。
脚本分别记录决策次数和成功派发次数、原始运行状态、位置及检测坐标，并监听游戏 `onGameover` 信号。
结果按时间分别存入 `artifacts/self-eval/YYYYMMDD-HHMMSS/`，状态中断即停止发送动作。未知中断时存活/死亡状态保持 `null`，不得用观测时长宣称零死亡。
`raw_lane` 仅记录原始值，不作为已校准的车道反馈。桌面模式尚无对应的游戏状态观测。

沙盒启动时会备份原始 `GameSettings`，仅设置游戏自身的 `tutorial=true` 完成标记并重载，
随后在菜单及开跑后验证教程确已关闭。自检遇到教程启用、模式未知或局内位置倒退时不计为正常模式验收。
沙盒以人物世界横坐标 `-20/0/20` 校正车道，过渡中的坐标保持未知；这项反馈不适用于桌面纯视觉模式。
实验中的轨道线拟合已修复历史截图的右车误分，但正常模式复测仍有错误和漏检，
**当前不能宣称稳定托管或零死亡**，详见 [教程与实战复验](docs/tutorial-and-normal-mode-20261026.md)。

后续修复已把有界横栏漏检预测、明显框重叠判据、侧车离场确认、斜坡重复框消歧及背景侧壁过滤接入决策。
沙盒另使用与画布同步的相机参考点，并由画面的消失点修正远景偏差；桌面仍依赖视觉拟合。
这些能力的离线回归与实际跑局结果分别记录在 [时序决策修复与实测](docs/temporal-policy-20261026.md)。

## 独立双视图与当前检查点

`run_dual_view.bat --observe` 打开左侧 AI 观察窗和右侧原始游戏窗口。
检测框、ByteTrack 目标 ID、车道线、建议动作、中文原因和时序信息只在左侧显示。
点击左窗后，空格切换观察/托管，Q 或 Esc 退出。游戏中断后观察窗保留，不会自行购买复活。

**当前暂停，自动托管仍未验收通过。** 90 项测试通过不等于实际跑局成功；最新实跑约 2.02 秒中断，动作派发为 0。
恢复后的优先项是固定输入与人物实际动作的逐项核验，再对照智能策略；详见 [阶段收尾](docs/checkpoint-20261027.md)。

2026-10-26 实跑已确认开跑链路有效，但复测在 5.43 秒进入未知状态，未完成 20 秒目标。
现场显示固定透视映射会在镜头偏移时把右侧列车归到中道，相关失败证据见 [实跑记录](docs/runtime-flight-20261026.md)，不能据单测认定实战稳定。

## 安装

```powershell
cd runner-automation-agent
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
```

## 为每款游戏准备数据

使用现成的 YOLO 检测格式标注，不重新造数。每款游戏各自保留一个 `data.yaml` 和数据目录，例如：

```text
datasets/
  subway-surfers/
    data.yaml
    images/train/  labels/train/
    images/val/    labels/val/
  bear-run/
    data.yaml
    images/train/  labels/train/
    images/val/    labels/val/
```

```yaml
path: D:/datasets/subway-surfers
train: images/train
val: images/val
names:
  0: train
  1: jump-barrier
```

类别名与标注应以所用数据集为准。数据集、权重和训练输出不入 Git。

## 命令

```powershell
runner-agent check-data --data D:/datasets/subway-surfers/data.yaml
runner-agent train --data D:/datasets/subway-surfers/data.yaml --model yolo11n.pt --name subway-surfer --epochs 50
runner-agent train --data D:/datasets/bear-run/data.yaml --model yolo11n.pt --name bear-run --epochs 50
runner-agent predict --weights D:/datasets/subway-surfers/runs/subway-surfer/weights/best.pt --source D:/samples/frame.png
```

也可使用 `python -m runner_agent.cli ...`。`--data` 支持按游戏切换数据配置；训练产生的权重按名称区分。

## 当前实现与其他游戏适配

- **已实现**：通用数据检查/训练/推理，桌面和 Playwright 采集，三车道决策，控制反馈，OpenCV/AR 显示；本地地铁跑酷权重已接入。
- **待适配**：熊大快跑等其他游戏的类别、权重、车道几何和动作时机；安卓采集与输入接口。
- MuMu 不是地铁跑酷的前置条件。游戏运行时选择合适的平台适配器；离线训练阶段不需要启动游戏。
- 检测框标注不是动作标签。共用检测器识别场景，各游戏策略再把检测结果转成动作。
- 历史 OneDrive `Images` 素材路径尚未完成当前工程适配。

## 三车道决策建议（原型）

```powershell
runner-agent advise --weights datasets/subway-surfers/runs/quick-test-2/weights/best.pt --source datasets/subway-surfers/images/val/subway_frame_0100.jpg
```

`advise` 只读取单帧检测结果并输出 `none/left/right/jump/roll` 建议，不会向游戏发送输入。当前原型按检测框横向中心映射到三个近似车道，以障碍框下沿越过归一化 `trigger_line=0.76` 作为触发条件；跳栏/滚栏走对应动作，列车障碍尝试建议切到相邻空道。

这是一条可检查的策略接口，不是已经验证可实战的自动驾驶策略。车道分界、触发线和障碍动作映射都要用真实游戏截图校准；单帧不包含障碍运动趋势，因此暂不接管按键。后续接入时序跟踪、动作时长和输入适配器之前，应先逐帧检查建议是否与画面一致。

