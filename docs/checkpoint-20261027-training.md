# 休息前收尾 · 2026-10-27

## 当前状态（此为落盘快照）

- 已按用户明确要求暂停，已完成 6/50 轮。运行：datasets/subway-surfers/runs/gpu-finetune-50e-w0-20261027。
- 最新已落盘指标：Precision 65.7%，Recall 69.1%，mAP50 74.7%，mAP50-95 52.2%。
- 用户随后明确选择“当前epoch完成后暂停”。第6轮验证和检查点保存完成后已停止训练；模拟浏览器、实跑脚本和AI窗口均关闭，未创建自动恢复任务。
- 单进程数据加载 workers=0、batch16、640、AMP、RTX4060。默认8进程因16GB内存不足而终止，旧尝试目录保留。
- 新目录的 best.pt 与 last.pt 已落盘。best 用于最终评估，last 保留训练恢复状态；当前都不是50轮最终验收结论。
- benchmark-real 的旧 PT、ONNX SHA256 已复核保持不变；546分版本仍为493a4df。尚未自动替换运行模型。

## 下次继续

1. 先读 results.csv、检查现有训练进程；不要重复启动同名训练。
2. 训练结束后确认50轮和最终验证正常结束，统一640分辨率比较新旧权重、查看逐类召回。
3. 回放保存的真实失败帧，区分漏检、分类错误、车道/高度状态适配与动作时机；训练更充分不能替代车顶策略修复。
4. 新模型通过评估后另导出ONNX，与PT核对结果，再接实跑，不覆盖旧模型。

## 只在训练进程已停止时恢复

```powershell
.venv-gpu/Scripts/python.exe -X utf8 -c "from ultralytics import YOLO; YOLO('datasets/subway-surfers/runs/gpu-finetune-50e-w0-20261027/weights/last.pt').train(resume=True,device=0,workers=0)"
```

保持电脑开机且不休眠，后台训练才能继续；不依赖游戏浏览器。

## 工作区与验证

- 本轮训练CLI --workers/--batch 参数验证3项通过；正常退出支持对应双视图9项通过。
- 保留用户原有 run_ai_sandbox.bat 和三个根目录 test_hero*.py/test_verify_lane.py；不纳入提交。
- tests/test_dual_view.py 出现纯换行格式脏状态，git diff无内容差异，不覆盖用户文件。
- 推理/显示重叠未证明降低延迟，实验补丁保存在 artifacts/performance/overlap-display-experiment.patch，正式脚本恢复稳定串行基线。

暂停验收：last.pt ZIP完整性通过；进程检查无本项目训练/实跑/专用浏览器残留。续训应从last.pt恢复第7轮，继续原50轮计划，不是重新从第1轮开始。旧默认模型未切换。

## 已恢复训练 · 2026-10-27

用户休息后明确要求继续，已复核无重复训练进程，并校验last.pt epoch=5（已完成第6轮）、优化器存在、CUDA可用，使用resume=True/device=0/workers=0恢复原50轮任务。暂停指令已由本次恢复指令撤销。旧PT/ONNX不替换，游戏浏览器仍关闭。

## 最新状态：训练完成并已首测

50轮及best.pt最终验证正常结束。新ONNX已单独导出并完成第一局测试；结果与局限见 docs/new-model-trial-20261027.md。旧默认权重未覆盖。先前运行中/暂停状态仅为历史记录。
