# 跑酷自动化通用框架

目标是复用同一条视觉自动化工程链路，支持《地铁跑酷》《熊出没之熊大快跑》等不同跑酷游戏。共用代码负责数据检查、模型训练和画面推理；每款游戏分别配置标注数据、训练权重、画面采集方式和动作映射。

## 本地训练说明

`train` 会在本机执行训练。默认从 Ultralytics 的 `yolo11n.pt` 通用预训练权重开始，再用指定游戏的本地标注数据微调，产出该游戏自己的模型权重。首次使用默认权重时，Ultralytics 可能需要下载初始权重；若要完全离线训练，可用 `--model` 指向本地已有权重文件。

这不是“一个权重直接通吃所有游戏”：可复用的是训练、推理、采集和控制框架；不同游戏的画面、障碍物类别和动作时机可能不同，通常需要各自微调模型和策略。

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

## 当前实现与待接入

- **已搭框架**：通用数据配置检查、Ultralytics 本地训练入口、图片/视频/摄像头推理入口。
- **待接入**：核对并连接已有数据路径；为每款游戏配置数据与权重；桌面/安卓画面采集适配器；按键控制适配器；障碍检测结果到跳/滚/左/右的游戏专属决策策略。
- MuMu 不是地铁跑酷的前置条件。游戏运行时选择合适的平台适配器；离线训练阶段不需要启动游戏。
- 检测框标注不是动作标签。共用检测器识别场景，各游戏策略再把检测结果转成动作。
- 之前提供的 OneDrive `Images` 路径当前在本机环境不可访问，尚未核对其目录结构和标注格式；路径恢复后先适配现有数据，不需要先做 Unity 造数。

## 三车道决策建议（原型）

```powershell
runner-agent advise --weights datasets/subway-surfers/runs/quick-test-2/weights/best.pt --source datasets/subway-surfers/images/val/subway_frame_0100.jpg
```

`advise` 只读取单帧检测结果并输出 `none/left/right/jump/roll` 建议，不会向游戏发送输入。当前原型按检测框横向中心映射到三个近似车道，以障碍框下沿越过归一化 `trigger_line=0.76` 作为触发条件；跳栏/滚栏走对应动作，列车障碍尝试建议切到相邻空道。

这是一条可检查的策略接口，不是已经验证可实战的自动驾驶策略。车道分界、触发线和障碍动作映射都要用真实游戏截图校准；单帧不包含障碍运动趋势，因此暂不接管按键。后续接入时序跟踪、动作时长和输入适配器之前，应先逐帧检查建议是否与画面一致。

