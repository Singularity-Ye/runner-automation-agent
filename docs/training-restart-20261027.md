# 正式训练启动与模型基线纠正 · 2026-10-27

## 已核实

当前旧权重 benchmark-real/weights/best.pt 的 args.yaml 为 epochs:2、imgsz:480、device:cpu；results.csv 仅2行训练结果。最后一轮 Precision .80666、Recall .42222、mAP50 .47294、mAP50-95 .33335。此前把80.7% Precision泛称为识别准确率、并把基准训练结束描述为模型已充分训练，不准确。

用户在本会话选择先正式训练新模型、保留旧权重，并要求关闭当前浏览器和实跑脚本。实跑已通过 stop.request 正常退出，工具会话返回0，项目专用浏览器进程已退出。

## 新训练（运行中）

- 起点：原 best.pt，全部499项模型参数成功迁移。
- 配置：50 epochs、imgsz640、batch16、device0、AMP；1825 train / 503 val，14类；不添加未经校对的伪标签。
- 输出：datasets/subway-surfers/runs/gpu-finetune-50e-20261027；原PT与ONNX不覆盖，SHA256保存在 artifacts/performance/baseline-weights-sha256.json。
- RTX4060 CUDA环境与546分基线一致。AMP检查会下载yolo26n.pt，仅用于数值检查，训练主模型仍是YOLO11n。
- 执行入口沿用 runner_agent.cli train，在进程环境设置 PYTHONPATH=src，不重复安装整个项目。

## 本轮运行逻辑与延迟实验

推理与上一帧显示重叠实验没有证明降低延迟：新日志末100帧约15.53FPS，capture中位14ms、inference24.31ms、decision_age55.72ms。已保留 artifacts/performance/overlap-display-experiment.patch，并恢复493a4df串行基线；仅保留 stop.request 正常退出支持。没有将该实验写为提速成功。

用户最后火车碰撞截图对应 artifacts/live-view/20261027-134817 的513–542帧：火车反复检出，人物X=20，高度34.61（车顶），策略连续输出无安全变道，随后从车顶下落并碰撞。该例不是模型完全没识别，车顶/斜坡与邻道安全评估仍需修正。缺少完整车道评估日志，不据此断言具体哪一个安全门错误。

## 后续验收

训练完成后对比新旧权重，尽量统一640分辨率与同一验证集；检查关键障碍召回、实际失败帧，而不是只看Precision或单局最高分。训练结束不等于实机托管稳定，也不自动覆盖现有默认权重。

## 内存适配后重启

默认8个train加载进程和验证加载进程导致16GB系统可用物理内存降至约155MB，首轮验证停滞。已停止精确匹配该训练及其子进程，不影响其他应用；保留第一次启动目录，无训练成果宣称。

正式训练改用 workers=0、batch16，目录为 gpu-finetune-50e-w0-20261027。CLI增加 --workers/--batch，默认workers0避免Windows进程扇出；其余50轮、640、GPU、起始权重不变。仍运行中，待完成再更新。

单进程首轮已完成并写入检查点：108.529秒，Precision .70664、Recall .49629、mAP50 .55458、mAP50-95 .40694；第二轮继续。释放加载进程后可用内存约1.84GB，避免了此前近乎耗尽的状态。新旧分辨率不同，此处仅报告训练进度，不声称受控对比胜出。当前速度50轮可能约一小时，实际以results.csv与进程结束状态为准。

训练入口示例（项目根目录，旧权重不变）：
```powershell
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
.venv-gpu/Scripts/python.exe -X utf8 -u -m runner_agent.cli train --data datasets/subway-surfers/data.yaml --model datasets/subway-surfers/runs/benchmark-real/weights/best.pt --name gpu-finetune-50e-w0-20261027 --epochs 50 --imgsz 640 --device 0 --workers 0 --batch 16
```
该名称已存在，不应重复启动同名训练。

## 最新：按用户要求暂停

当前epoch结束即暂停的指令已执行。完成6/50轮，Precision .65719、Recall .69133、mAP50 .74711、mAP50-95 .52224；第6轮last.pt已校验，训练进程已停止。旧权重保留，模型未部署替换。后续从last.pt续第7轮。
