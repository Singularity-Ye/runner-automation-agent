# 实跑与可视状态 · 2026-10-27

## 已实现

独立 AI 窗口保留 YOLO 检测框、类别和置信度，增加累计推理帧数、本帧是否推理、目标数量、WASD 动作映射与累计派发次数、人物 X/跳跃/翻滚状态。动作次数只累计已派发命令，不作为动作准确率或游戏接受率。

每次双视图实跑在 artifacts/live-view/时间目录记录 frames.jsonl，以及首帧和状态变化时的 AI 面板图片。新记录含捕获时间、处理耗时、框与跟踪 ID，可区分漏检、未决策、未派发和游戏中断。权重未修改。

## 已验证

- artifacts/input-probe/controller.json：LEFT 指令后 X 从 0 变为负值，随后碰撞顶回；不能推断其他方向均已验证。
- artifacts/input-probe/keyboard.json：对画布使用 Playwright ArrowUp/Down/Right/Left，本轮未观察到对应跳滚或横移；调用返回不代表人物动作，未将其切为默认后端。
- artifacts/live-view/20261027-131718：240 帧面板记录，37 个 running 采样帧都有检测目标，派发 LEFT/DOWN/RIGHT 各一次，DOWN 后观测到 rolling=true，LEFT 后到达 X=-20。第 37 帧进入 collision，未达到持续托管目标。
- 碰撞阶段继续推理，明确显示控制停止；菜单阶段暂停推理并显示识别暂停，不会把菜单等待伪装为持续识别。

## 剩余问题

本轮碰撞前仍出现横栏未及时动作，需用带框和时间戳的新记录继续回放定位。方向键事件链路尚未验证成功；当前使用原生 controller 控制。检测置信度不能解释为 WASD 准确率。

最终面板复验：artifacts/live-view/20261027-131911 共 120 帧、11 个 running 采样帧、0 次派发，随后 collision。YOLO 正常产出 boxtrain/train，但决策持续等待；没有持续托管成功。双视图定向测试 6 项通过。
