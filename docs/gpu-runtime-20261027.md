# GPU 实时运行基线 · 2026-10-27

## 事实与环境

硬件为 NVIDIA RTX 4060 Laptop 8GB。原 C:/Python313 的用户包为 torch 2.12.0+cpu，原先 YOLO 没有使用显卡。

本项目新建 .venv-gpu（继承已有通用依赖），仅在隔离环境安装 torch 2.11.0+cu128 / torchvision 0.26.0+cu128；已验证 torch.cuda.is_available() 为真，实际设备 cuda:0。全局 CPU 环境未替换。

同一 best.pt 导出 best.onnx（FP16，固定 384×640，opset17）。使用 onnxruntime-gpu==1.24.4 的 CUDAExecutionProvider；1.31.1 要求 CUDA13，实际回退 CPU，故不采用。ONNX 运行依赖沿用 PyTorch 附带的 CUDA12/cuDNN9 DLL，无需改驱动。

六张真实现场图比较见 artifacts/performance/onnx-parity.json：类别/目标数量一致，置信度差约 0.002 以内；这不是全验证集精度复验。

复现环境（在项目根目录执行；复用现有基础依赖）：

```powershell
python -m venv --system-site-packages .venv-gpu
.venv-gpu/Scripts/python.exe -m pip install --ignore-installed --no-deps torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu128
.venv-gpu/Scripts/python.exe -m pip install onnx onnxruntime-gpu==1.24.4
```

## 已实现

- run_dual_view.bat 优先使用项目 GPU 环境及现有 best.onnx；支持 --weights 覆盖。默认 AI 托管。
- 模型半精度使用当前 Ultralytics 的 quantize=16，消除 deprecated half 每帧告警。
- 抓帧、透视投影和游戏状态合并为同一次浏览器读取，动作派发时仍在 JS 中检查游戏处于可操作状态。
- 面板文字缓存，标签约 5Hz 更新，每一帧图像和检测框仍刷新；原生窗口负责缩放。
- 左侧窗口 WASD/方向键手动派发，R 仅从 menu 开局，空格切换托管。按键累计次数不再伪装成动作概率。
- YOLO 在菜单也执行预览推理，但菜单不派发操作。画面显示真实状态。
- 新日志包含分段耗时；进入 collision 时保存此前最多60张原始帧，便于复盘漏检与触发窗口。
- 用户截图对应的推理帧256/257先后识别 jump-roll-barrier（.55/.85），框底185/360和203/360，随后258进入碰撞；帧间隔约150–170ms。原 .68 触发偏晚，针对这一类别增加 .58 触发线。属于定向修正，不能推广为所有横栏通用碰撞线。

## 实测与成绩

原串行 CPU 链路约6–8FPS；GPU PyTorch加面板/通信优化后约12FPS；GPU ONNX实跑约14–19FPS。曾测最近100帧18.67FPS，但较长局内区段平均15.24FPS。没有达到稳定24–30FPS。

纯模型基准：GPU PyTorch约27ms，GPU ONNX约18.5ms/次（含调用开销）。整链路仍包括浏览器抓帧、CPU/GPU转换、跟踪、规则、绘图与窗口显示，不能把纯模型倒数当成游戏控制帧率。

用户截图确认本轮结算546分、62金币，已保存 artifacts/performance/user-score-546.png。对应运行记录目录 artifacts/live-view/20261027-134121，分段汇总见 artifacts/performance/live-onnx-summary.json。其中连续 running 状态区段采样34.77秒、531帧、平均15.24FPS，正常模式标记持续通过，脚本记录左右各2次、下滚2次，无左侧手动命令记录。游戏状态中断区段不拼接成无碰撞存活时长；右侧直接键盘输入没有被本日志追踪。

## 待做

当前仍是串行链路。下一步先让抓帧/显示与单个推理工作线程重叠，限制在途帧数量，保留同帧图像、坐标和时间戳，避免旧帧积压。TensorRT FP16是可比较的后续部署后端；本轮未安装或验证。继续依据完整链路延迟、漏检现场与多局成绩评估，不以FPS单项宣布完成。

## 官方参考

- https://docs.ultralytics.com/modes/predict/ ：device、quantize、imgsz、stream_buffer；视频流丢弃旧帧避免积压，单张numpy输入不能靠设置stream_buffer自动实现异步管线。
- https://docs.ultralytics.com/integrations/tensorrt/ ：NVIDIA平台的优化部署格式。
- https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html ：CUDA/cuDNN兼容与PyTorch DLL复用。

验证：96 项单测通过；GPU、运行时提供程序、真实双视图与上述成绩分别有对应证据。
