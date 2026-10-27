from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import yaml

from .config import DEFAULT_MODEL, configured_data_yaml
from .policy import Detection, LanePolicy


def _resolve_split(base: Path, value: Any) -> list[Path]:
    values = value if isinstance(value, list) else [value]
    result: list[Path] = []
    for item in values:
        path = Path(str(item)).expanduser()
        result.append(path if path.is_absolute() else (base / path).resolve())
    return result


def check_dataset(data_yaml: Path) -> int:
    if not data_yaml.is_file():
        raise FileNotFoundError(f"找不到数据配置文件：{data_yaml}")
    data = yaml.safe_load(data_yaml.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("data.yaml 必须是 YAML 字典")

    root = Path(str(data.get("path", data_yaml.parent))).expanduser()
    if not root.is_absolute():
        root = (data_yaml.parent / root).resolve()

    names = data.get("names")
    if isinstance(names, list):
        class_count = len(names)
    elif isinstance(names, dict):
        class_count = len(names)
    else:
        raise ValueError("data.yaml 缺少 names 类别定义")

    checked = 0
    for split in ("train", "val", "test"):
        if split not in data:
            continue
        paths = _resolve_split(root, data[split])
        missing = [path for path in paths if not path.exists()]
        if missing:
            raise FileNotFoundError(f"{split} 数据路径不存在：{missing[0]}")
        checked += len(paths)
        print(f"{split}: {len(paths)} 个路径已找到")

    if "train" not in data or "val" not in data:
        raise ValueError("训练配置至少需要 train 和 val 两个数据划分")
    print(f"类别数：{class_count}；数据配置：{data_yaml}")
    return checked


def train(data_yaml: Path, model_name: str, run_name: str, epochs: int, imgsz: int, device: str, workers: int = 0, batch: int = 16) -> None:
    if workers < 0 or batch <= 0:
        raise ValueError("workers 必须非负，batch 必须为正")
    check_dataset(data_yaml)
    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise RuntimeError("未安装训练依赖，请先执行 pip install -e .") from exc

    model = YOLO(model_name)
    model.train(
        data=str(data_yaml),
        epochs=epochs,
        imgsz=imgsz,
        device=device,
        workers=workers,
        batch=batch,
        project=str(data_yaml.parent / "runs"),
        name=run_name,
    )


def predict(weights: Path, source: str, conf: float) -> None:
    if not weights.is_file():
        raise FileNotFoundError(f"找不到模型权重：{weights}")
    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise RuntimeError("未安装推理依赖，请先执行 pip install -e .") from exc

    YOLO(str(weights)).predict(source=source, conf=conf, save=True)


def advise(weights: Path, source: str, conf: float) -> None:
    if not weights.is_file():
        raise FileNotFoundError(f"找不到模型权重：{weights}")
    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise RuntimeError("未安装推理依赖，请先执行 pip install -e .") from exc

    results = YOLO(str(weights)).predict(source=source, conf=conf, save=True)
    if len(results) != 1:
        raise ValueError("advise 当前仅支持单张图片；视频逐帧策略需接入时序跟踪")
    result = results[0]
    height, width = result.orig_shape
    detections: list[Detection] = []
    for box in result.boxes:
        x1, y1, x2, y2 = (float(value) for value in box.xyxy[0].cpu().tolist())
        class_id = int(box.cls[0].item())
        detections.append(Detection(
            class_name=str(result.names[class_id]),
            confidence=float(box.conf[0].item()),
            xyxy=(x1 / width, y1 / height, x2 / width, y2 / height),
        ))

    advice = LanePolicy().advise(detections)
    print(json.dumps({
        "action": advice.action.value,
        "current_lane": advice.current_lane,
        "target_lane": advice.target_lane,
        "hazard_class": advice.hazard_class,
        "reason": advice.reason,
        "detections": len(detections),
    }, ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="runner-agent", description="可复用跑酷视觉自动化框架")
    commands = parser.add_subparsers(dest="command", required=True)

    check = commands.add_parser("check-data", help="检查 YOLO 数据配置和划分路径")
    check.add_argument("--data", help="data.yaml 路径；也可设置 RUNNER_DATA_YAML")

    fit = commands.add_parser("train", help="训练障碍物检测基线")
    fit.add_argument("--data", help="data.yaml 路径；也可设置 RUNNER_DATA_YAML")
    fit.add_argument("--model", default=DEFAULT_MODEL, help="Ultralytics 预训练模型")
    fit.add_argument("--name", default="baseline", help="本次训练名称，例如 subway-surfer 或 bear-run")
    fit.add_argument("--epochs", type=int, default=50)
    fit.add_argument("--imgsz", type=int, default=640)
    fit.add_argument("--workers",type=int,default=0,help="数据加载进程数；Windows/16GB内存建议0")
    fit.add_argument("--batch",type=int,default=16)
    fit.add_argument("--device", default="", help="空值自动选择；也可填 cpu、0 等")

    infer = commands.add_parser("predict", help="对图片、视频或摄像头源做检测")
    infer.add_argument("--weights", required=True, type=Path)
    infer.add_argument("--source", required=True, help="图片/视频路径或 Ultralytics 支持的源")
    infer.add_argument("--conf", type=float, default=0.25)

    decision = commands.add_parser("advise", help="根据单帧检测结果输出三车道动作建议，不发送按键")
    decision.add_argument("--weights", required=True, type=Path)
    decision.add_argument("--source", required=True, help="单张游戏截图")
    decision.add_argument("--conf", type=float, default=0.25)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    try:
        if args.command == "check-data":
            check_dataset(configured_data_yaml(args.data))
        elif args.command == "train":
            train(configured_data_yaml(args.data), args.model, args.name, args.epochs, args.imgsz, args.device, args.workers, args.batch)
        elif args.command == "predict":
            predict(args.weights.expanduser().resolve(), args.source, args.conf)
        elif args.command == "advise":
            advise(args.weights.expanduser().resolve(), args.source, args.conf)
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

