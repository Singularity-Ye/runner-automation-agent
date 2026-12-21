"""Lightweight local YOLO bounding-box editor optimized for fixing missing `wall` labels on burst frames."""
from __future__ import annotations

import argparse
import io
import shutil
from dataclasses import dataclass
from pathlib import Path
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageTk

DEFAULT_CLASSES = [
    "boots-powerup",
    "boxtrain",
    "jump-barrier",
    "jump-electric",
    "jump-hedge",
    "jump-roll-barrier",
    "jump-trash",
    "ledge",
    "pogstick-powerup",
    "ramp",
    "roll-barrier",
    "train",
    "undercover-barrier",
    "wall",
]

QUICK_CLASSES = [
    ("1", 13, "wall"),
    ("2", 1, "boxtrain"),
    ("3", 11, "train"),
    ("4", 5, "jump-roll-barrier"),
    ("5", 2, "jump-barrier"),
    ("6", 10, "roll-barrier"),
]


@dataclass
class YoloBox:
    cls_id: int
    cx: float
    cy: float
    w: float
    h: float

    def to_line(self) -> str:
        return f"{self.cls_id} {self.cx:.6f} {self.cy:.6f} {self.w:.6f} {self.h:.6f}"

    def to_xyxy(self, img_w: float, img_h: float) -> tuple[float, float, float, float]:
        x1 = (self.cx - self.w / 2.0) * img_w
        y1 = (self.cy - self.h / 2.0) * img_h
        x2 = (self.cx + self.w / 2.0) * img_w
        y2 = (self.cy + self.h / 2.0) * img_h
        return x1, y1, x2, y2

    @classmethod
    def from_xyxy(cls, cls_id: int, x1: float, y1: float, x2: float, y2: float, img_w: float, img_h: float) -> "YoloBox":
        lo_x, hi_x = max(0.0, min(x1, x2)), min(img_w, max(x1, x2))
        lo_y, hi_y = max(0.0, min(y1, y2)), min(img_h, max(y1, y2))
        bw = max(0.0, (hi_x - lo_x) / img_w)
        bh = max(0.0, (hi_y - lo_y) / img_h)
        cx = max(0.0, min(1.0, ((lo_x + hi_x) / 2.0) / img_w))
        cy = max(0.0, min(1.0, ((lo_y + hi_y) / 2.0) / img_h))
        return cls(cls_id=cls_id, cx=cx, cy=cy, w=bw, h=bh)


def load_yolo_boxes(label_path: Path) -> list[YoloBox]:
    if not label_path.is_file():
        return []
    boxes: list[YoloBox] = []
    for raw in label_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        parts = raw.strip().split()
        if len(parts) < 5:
            continue
        boxes.append(YoloBox(int(parts[0]), float(parts[1]), float(parts[2]), float(parts[3]), float(parts[4])))
    return boxes


def save_yolo_boxes(label_path: Path, boxes: list[YoloBox]) -> None:
    label_path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(b.to_line() for b in boxes)
    label_path.write_text(text + ("\n" if text else ""), encoding="utf-8")


def find_containing_box(boxes: list[YoloBox], px: float, py: float, img_w: float, img_h: float) -> int | None:
    """Return index of the smallest bounding box containing (px, py) in canvas coordinates."""
    best_idx = None
    best_area = float("inf")
    for idx, box in enumerate(boxes):
        x1, y1, x2, y2 = box.to_xyxy(img_w, img_h)
        if x1 <= px <= x2 and y1 <= py <= y2:
            area = (x2 - x1) * (y2 - y1)
            if area < best_area:
                best_area = area
                best_idx = idx
    return best_idx


PALETTE = [
    "#FF2E55", "#00B8FF", "#FF9100", "#00E676", "#E040FB",
    "#FFD600", "#38BDF8", "#FB7185", "#A3E635", "#2DD4BF",
    "#C084FC", "#FF1493", "#FF6B6B", "#22D3EE", "#F97316", "#FACC15",
]
QUICK_HOTKEYS = ("1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-", "=", "q", "e", "r", "t")


def build_quick_classes(classes: list[str]) -> tuple[list[tuple[str, int, str]], int]:
    """Return ([(hotkey, cls_id, name), ...], default_cls_id) for any dataset classes list."""
    if len(classes) >= 14 and classes[13] == "wall":
        return list(QUICK_CLASSES), 13
    quick = [(QUICK_HOTKEYS[idx], idx, name) for idx, name in enumerate(classes[: len(QUICK_HOTKEYS)])]
    return quick, 0


def _tk_key_event(key_label: str) -> str:
    if key_label == "-":
        return "<KeyPress-minus>"
    if key_label == "=":
        return "<KeyPress-equal>"
    if len(key_label) == 1 and key_label.isalpha():
        return f"<{key_label.lower()}>"
    return key_label


def _box_color(cls_id: int, *, subway_mode: bool = False) -> str:
    if subway_mode:
        if cls_id == 13:
            return "#FF2E55"
        if cls_id == 1:
            return "#00B8FF"
        if cls_id == 11:
            return "#FF9100"
        if cls_id in (2, 5, 10):
            return "#00E676"
    return PALETTE[cls_id % len(PALETTE)]


class YoloLabelApp:
    def __init__(self, dataset_dir: Path, max_display_height: int = 860) -> None:
        self.dataset_dir = dataset_dir
        self.images_dir = dataset_dir / "images"
        self.labels_dir = dataset_dir / "labels"
        self.excluded_dir = dataset_dir / "excluded"
        classes_file = dataset_dir / "classes.txt"
        self.classes = (
            [c.strip() for c in classes_file.read_text(encoding="utf-8").splitlines() if c.strip()]
            if classes_file.is_file()
            else list(DEFAULT_CLASSES)
        )
        self._is_subway = len(self.classes) >= 14 and self.classes[13] == "wall"
        self.images = sorted(self.images_dir.glob("*.jpg"))
        if not self.images:
            raise FileNotFoundError(f"No .jpg files found in {self.images_dir}")

        self.max_display_height = max_display_height
        self.index = 0
        self.quick_classes, self.active_cls = build_quick_classes(self.classes)
        self.boxes: list[YoloBox] = []
        self.undo_stack: list[list[YoloBox]] = []
        self.prev_copied_boxes: list[YoloBox] = []
        self.drag_start: tuple[float, float] | None = None
        self.drag_rect = None
        self.hover_pos: tuple[float, float] = (0.0, 0.0)
        self.scale = 1.0
        self.disp_w = 500
        self.disp_h = 800
        self._photo = None

        self.root = tk.Tk()
        self.root.title("Runner YOLO 快速改框器")
        self.root.configure(bg="#141821")

        main_frame = tk.Frame(self.root, bg="#141821")
        main_frame.pack(fill="both", expand=True, padx=10, pady=10)

        self.canvas = tk.Canvas(main_frame, bg="#0D1117", highlightthickness=1, highlightbackground="#334155")
        self.canvas.pack(side="left", fill="both", expand=True)

        side = tk.Frame(main_frame, width=300, bg="#1B2230")
        side.pack(side="right", fill="y", padx=(10, 0))
        side.pack_propagate(False)

        self.status_var = tk.StringVar()
        tk.Label(
            side, textvariable=self.status_var, justify="left", anchor="w",
            bg="#1B2230", fg="#F8FAFC", font=("Consolas", 10, "bold"), wraplength=275
        ).pack(fill="x", padx=12, pady=(12, 8))

        tk.Label(side, text="当前绘制类别（数字键快速切换）:", bg="#1B2230", fg="#94A3B8", font=("Microsoft YaHei UI", 9)).pack(anchor="w", padx=12)
        self.cls_var = tk.IntVar(value=self.active_cls)
        compact = len(self.quick_classes) > 12
        rb_font = ("Consolas", 9, "bold") if compact else ("Consolas", 10, "bold")
        rb_pad = 0 if compact else 2
        for key_label, cls_id, name in self.quick_classes:
            rb = tk.Radiobutton(
                side, text=f"[{key_label}] {cls_id}: {name}",
                variable=self.cls_var, value=cls_id, command=self._on_cls_select,
                bg="#1B2230", fg=_box_color(cls_id), selectcolor="#0F172A",
                activebackground="#1B2230", font=rb_font, anchor="w"
            )
            rb.pack(fill="x", padx=16, pady=rb_pad)

        self.combo_var = tk.StringVar(value=f"{self.active_cls}: {self.classes[self.active_cls]}")
        combo = ttk.Combobox(
            side, textvariable=self.combo_var, state="readonly",
            values=[f"{i}: {n}" for i, n in enumerate(self.classes)]
        )
        combo.pack(fill="x", padx=12, pady=(6, 12))
        combo.bind("<<ComboboxSelected>>", self._on_combo_select)

        primary_hint = "wall" if self._is_subway else self.classes[0]
        help_text = (
            "操作速查：\n"
            "• 左键拖拽：画当前选中类别框\n"
            "• 右键点框：删除误框\n"
            f"• 鼠标悬停 + W：一键把该框改成当前选中类别（默认 {primary_hint}）\n"
            "• C 键：复制上一张图的同框继续微调\n"
            "• A / D 或 方向键：保存并切上/下一张\n"
            "• Z 键：撤销本张上一步操作\n"
            "• Delete：把废图移出到 excluded/"
        )
        tk.Label(
            side, text=help_text, justify="left", anchor="w",
            bg="#0F172A", fg="#CBD5E1", font=("Microsoft YaHei UI", 9), wraplength=270, padx=10, pady=10
        ).pack(fill="x", padx=12, pady=(0, 12))

        nav = tk.Frame(side, bg="#1B2230")
        nav.pack(fill="x", padx=12, pady=4)
        tk.Button(nav, text="← 上一张 (A)", command=self.prev_image, bg="#334155", fg="#FFFFFF").pack(side="left", expand=True, fill="x", padx=(0, 4))
        tk.Button(nav, text="下一张 (D) →", command=self.next_image, bg="#2563EB", fg="#FFFFFF").pack(side="right", expand=True, fill="x", padx=(4, 0))

        copy_btn_label = "复制上帧 wall 框 (C)" if self._is_subway else "复制上帧标注框 (C)"
        tk.Button(side, text=copy_btn_label, command=self.copy_prev_walls, bg="#7C3AED", fg="#FFFFFF").pack(fill="x", padx=12, pady=6)
        tk.Button(side, text="移出废图 (Del)", command=self.exclude_current, bg="#991B1B", fg="#FFFFFF").pack(fill="x", padx=12, pady=2)

        self.canvas.bind("<ButtonPress-1>", self._on_left_down)
        self.canvas.bind("<B1-Motion>", self._on_left_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_left_up)
        self.canvas.bind("<Button-3>", self._on_right_click)
        self.canvas.bind("<Motion>", self._on_motion)

        for key_label, cls_id, _ in self.quick_classes:
            self.root.bind(_tk_key_event(key_label), lambda _e, cid=cls_id: self._select_cls(cid))
        self.root.bind("<a>", lambda _e: self.prev_image())
        self.root.bind("<Left>", lambda _e: self.prev_image())
        self.root.bind("<d>", lambda _e: self.next_image())
        self.root.bind("<Right>", lambda _e: self.next_image())
        self.root.bind("<space>", lambda _e: self.next_image())
        self.root.bind("<c>", lambda _e: self.copy_prev_walls())
        self.root.bind("<w>", lambda _e: self._reclassify_hover_to_wall())
        self.root.bind("<z>", lambda _e: self.undo())
        self.root.bind("<s>", lambda _e: self.save_current())
        self.root.bind("<Delete>", lambda _e: self.exclude_current())

        self._load_current()

    def _select_cls(self, cls_id: int) -> None:
        self.active_cls = cls_id
        self.cls_var.set(cls_id)
        self.combo_var.set(f"{cls_id}: {self.classes[cls_id]}")
        self._update_status()

    def _on_cls_select(self) -> None:
        self._select_cls(self.cls_var.get())

    def _on_combo_select(self, _event=None) -> None:
        cid = int(self.combo_var.get().split(":", 1)[0])
        self._select_cls(cid)

    def _current_label_path(self) -> Path:
        return self.labels_dir / f"{self.images[self.index].stem}.txt"

    def _push_undo(self) -> None:
        self.undo_stack.append([YoloBox(b.cls_id, b.cx, b.cy, b.w, b.h) for b in self.boxes])

    def _load_current(self) -> None:
        img_path = self.images[self.index]
        pil = Image.open(io.BytesIO(img_path.read_bytes())).convert("RGB")
        ow, oh = pil.size
        self.scale = min(1.0, self.max_display_height / max(1, oh))
        self.disp_w = max(1, round(ow * self.scale))
        self.disp_h = max(1, round(oh * self.scale))
        if self.scale < 1.0:
            pil = pil.resize((self.disp_w, self.disp_h), Image.Resampling.BILINEAR)
        self._photo = ImageTk.PhotoImage(pil)
        self.canvas.config(width=self.disp_w, height=self.disp_h)
        self.boxes = load_yolo_boxes(self._current_label_path())
        self.undo_stack.clear()
        self._redraw()

    def _update_status(self) -> None:
        name = self.images[self.index].name
        if self._is_subway:
            wall_cnt = sum(1 for b in self.boxes if b.cls_id == 13)
            box_summary = f"当前帧框数: {len(self.boxes)} (wall: {wall_cnt})"
        else:
            box_summary = f"当前帧框数: {len(self.boxes)}"
        self.status_var.set(
            f"[{self.index + 1}/{len(self.images)}] {name}\n"
            f"{box_summary}\n"
            f"绘制模式: {self.active_cls} ({self.classes[self.active_cls]})"
        )

    def _redraw(self) -> None:
        self.canvas.delete("all")
        if self._photo is not None:
            self.canvas.create_image(0, 0, anchor="nw", image=self._photo)
        for box in self.boxes:
            x1, y1, x2, y2 = box.to_xyxy(self.disp_w, self.disp_h)
            color = _box_color(box.cls_id, subway_mode=self._is_subway)
            width = 3 if (self._is_subway and box.cls_id == 13) else 2
            self.canvas.create_rectangle(x1, y1, x2, y2, outline=color, width=width)
            cname = self.classes[box.cls_id] if 0 <= box.cls_id < len(self.classes) else str(box.cls_id)
            self.canvas.create_text(x1 + 3, max(12, y1 - 8), anchor="w", text=cname, fill=color, font=("Consolas", 10, "bold"))
        self._update_status()

    def _on_motion(self, event) -> None:
        self.hover_pos = (float(event.x), float(event.y))

    def _on_left_down(self, event) -> None:
        self.drag_start = (float(event.x), float(event.y))
        if self.drag_rect is not None:
            self.canvas.delete(self.drag_rect)
            self.drag_rect = None

    def _on_left_drag(self, event) -> None:
        if self.drag_start is None:
            return
        if self.drag_rect is not None:
            self.canvas.delete(self.drag_rect)
        self.drag_rect = self.canvas.create_rectangle(
            self.drag_start[0], self.drag_start[1], event.x, event.y,
            outline=_box_color(self.active_cls, subway_mode=self._is_subway), width=2, dash=(4, 2)
        )

    def _on_left_up(self, event) -> None:
        if self.drag_start is None:
            return
        x0, y0 = self.drag_start
        self.drag_start = None
        if self.drag_rect is not None:
            self.canvas.delete(self.drag_rect)
            self.drag_rect = None
        if abs(event.x - x0) < 8 or abs(event.y - y0) < 8:
            return
        self._push_undo()
        self.boxes.append(YoloBox.from_xyxy(self.active_cls, x0, y0, float(event.x), float(event.y), self.disp_w, self.disp_h))
        self.save_current()
        self._redraw()

    def _on_right_click(self, event) -> None:
        idx = find_containing_box(self.boxes, float(event.x), float(event.y), self.disp_w, self.disp_h)
        if idx is None:
            return
        self._push_undo()
        self.boxes.pop(idx)
        self.save_current()
        self._redraw()

    def _reclassify_hover_to_wall(self) -> None:
        idx = find_containing_box(self.boxes, self.hover_pos[0], self.hover_pos[1], self.disp_w, self.disp_h)
        if idx is None:
            return
        self._push_undo()
        self.boxes[idx].cls_id = self.active_cls
        self.save_current()
        self._redraw()

    def copy_prev_walls(self) -> None:
        if not self.prev_copied_boxes:
            return
        self._push_undo()
        for b in self.prev_copied_boxes:
            self.boxes.append(YoloBox(b.cls_id, b.cx, b.cy, b.w, b.h))
        self.save_current()
        self._redraw()

    def undo(self) -> None:
        if not self.undo_stack:
            return
        self.boxes = self.undo_stack.pop()
        self.save_current()
        self._redraw()

    def save_current(self) -> None:
        save_yolo_boxes(self._current_label_path(), self.boxes)

    def next_image(self) -> None:
        self.save_current()
        preferred = [YoloBox(b.cls_id, b.cx, b.cy, b.w, b.h) for b in self.boxes if b.cls_id == self.active_cls]
        if not preferred and not self._is_subway:
            preferred = [YoloBox(b.cls_id, b.cx, b.cy, b.w, b.h) for b in self.boxes]
        if preferred:
            self.prev_copied_boxes = preferred
        if self.index < len(self.images) - 1:
            self.index += 1
            self._load_current()

    def prev_image(self) -> None:
        self.save_current()
        if self.index > 0:
            self.index -= 1
            self._load_current()

    def exclude_current(self) -> None:
        img_path = self.images[self.index]
        lbl_path = self._current_label_path()
        self.excluded_dir.mkdir(parents=True, exist_ok=True)
        shutil.move(str(img_path), str(self.excluded_dir / img_path.name))
        if lbl_path.is_file():
            shutil.move(str(lbl_path), str(self.excluded_dir / lbl_path.name))
        self.images.pop(self.index)
        if not self.images:
            self.root.destroy()
            return
        if self.index >= len(self.images):
            self.index = len(self.images) - 1
        self._load_current()

    def run(self) -> None:
        self.root.mainloop()


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description="Lightweight local YOLO box editor.")
    parser.add_argument("--dataset-dir", type=Path, default=root / "datasets" / "mumu-wall-hard-examples")
    parser.add_argument("--max-height", type=int, default=860)
    args = parser.parse_args()
    YoloLabelApp(args.dataset_dir, max_display_height=args.max_height).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
