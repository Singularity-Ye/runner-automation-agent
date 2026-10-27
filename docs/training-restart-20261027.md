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
