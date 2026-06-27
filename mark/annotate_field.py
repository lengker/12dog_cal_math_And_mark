"""
场地标注工具：选择左/右半场，在 8 个白色框内放置 4 种标记（每种最多 2 个）。

使用 tkinter 显示界面（兼容 opencv-python-headless 环境）。
"""

from __future__ import annotations

import json
import tkinter as tk
from dataclasses import dataclass, field
from pathlib import Path
from tkinter import messagebox
from typing import Dict, List, Optional, Tuple

from mark_protocol import (
    EXPECTED_PLACEMENTS,
    TOPIC_NAME,
    build_slot_array,
    validate_placements,
)
from ros_publisher import FieldMarkPublisher

import cv2
import numpy as np
from PIL import Image, ImageTk

# ── 路径 ──────────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent
FIGURES_DIR = BASE_DIR / "figures"
BG_PATH = FIGURES_DIR / "bg.png"
OUTPUT_DIR = BASE_DIR / "output"

MARKER_FILES = {
    "instrument": FIGURES_DIR / "blue_instrument.png",
    "tool": FIGURES_DIR / "gray_tool.png",
    "food": FIGURES_DIR / "green_food.png",
    "medicine": FIGURES_DIR / "red_medicine.png",
}

MARKER_LABELS = {
    "instrument": "仪器 (蓝)",
    "tool": "工具 (灰)",
    "food": "食品 (绿)",
    "medicine": "药品 (红)",
}

MARKER_KEYS = {
    "1": "instrument",
    "2": "tool",
    "3": "food",
    "4": "medicine",
}

MAX_PER_TYPE = 2

LEFT_BOXES: List[Tuple[int, int, int, int]] = [
    (256, 525, 289, 559),
    (377, 525, 410, 559),
    (497, 525, 530, 559),
    (618, 526, 652, 559),
    (256, 647, 289, 680),
    (377, 647, 410, 680),
    (497, 647, 530, 680),
    (618, 647, 652, 680),
]

RIGHT_BOXES: List[Tuple[int, int, int, int]] = [
    (901, 526, 934, 559),
    (1022, 525, 1055, 559),
    (1143, 525, 1176, 559),
    (1263, 525, 1296, 559),
    (901, 647, 934, 680),
    (1022, 647, 1055, 680),
    (1143, 647, 1176, 680),
    (1263, 647, 1296, 680),
]

LEFT_CROP = (176, 445, 732, 760)
RIGHT_CROP = (821, 445, 1376, 760)

# 标注模式下放大显示的目标宽度（允许放大 >1）
ANNOTATE_TARGET_WIDTH = 1500
HIT_MARGIN = 16

PANEL_H = 120


@dataclass
class AnnotationState:
    side: Optional[str] = None
    selected_marker: str = "instrument"
    placements: Dict[int, str] = field(default_factory=dict)


def load_rgba(path: Path) -> np.ndarray:
    img = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if img is None:
        raise FileNotFoundError(f"无法加载图片: {path}")
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
    elif img.shape[2] == 3:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
    return img


def overlay_rgba(base: np.ndarray, overlay: np.ndarray, x: int, y: int) -> None:
    h, w = overlay.shape[:2]
    bh, bw = base.shape[:2]
    x1, y1 = max(0, x), max(0, y)
    x2, y2 = min(bw, x + w), min(bh, y + h)
    if x1 >= x2 or y1 >= y2:
        return
    ox1, oy1 = x1 - x, y1 - y
    ox2, oy2 = ox1 + (x2 - x1), oy1 + (y2 - y1)
    alpha = overlay[oy1:oy2, ox1:ox2, 3:4].astype(np.float32) / 255.0
    fg = overlay[oy1:oy2, ox1:ox2, :3].astype(np.float32)
    bg = base[y1:y2, x1:x2].astype(np.float32)
    base[y1:y2, x1:x2] = (fg * alpha + bg * (1 - alpha)).astype(np.uint8)


def bgr_to_pil(img: np.ndarray) -> Image.Image:
    return Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))


def box_center(box: Tuple[int, int, int, int]) -> Tuple[int, int]:
    x1, y1, x2, y2 = box
    return (x1 + x2) // 2, (y1 + y2) // 2


def count_marker(state: AnnotationState, marker_type: str) -> int:
    return sum(1 for m in state.placements.values() if m == marker_type)


def hit_box(
    boxes: List[Tuple[int, int, int, int]],
    crop: Tuple[int, int, int, int],
    scale: float,
    click_x: int,
    click_y: int,
    panel_h: int = 0,
) -> Optional[int]:
    cx1, cy1, _, _ = crop
    img_x = click_x / scale + cx1
    img_y = (click_y - panel_h) / scale + cy1
    for i, (x1, y1, x2, y2) in enumerate(boxes):
        margin = HIT_MARGIN
        if x1 - margin <= img_x <= x2 + margin and y1 - margin <= img_y <= y2 + margin:
            return i
    return None


class FieldAnnotator:
    def __init__(self) -> None:
        self.bg = load_rgba(BG_PATH)
        self.bg_bgr = cv2.cvtColor(self.bg, cv2.COLOR_BGRA2BGR) if self.bg.shape[2] == 4 else self.bg.copy()

        self.markers: Dict[str, np.ndarray] = {}
        self.marker_thumbs: Dict[str, ImageTk.PhotoImage] = {}
        for key, path in MARKER_FILES.items():
            self.markers[key] = load_rgba(path)

        self.state = AnnotationState()
        self.mode = "select_side"
        self._display_scale = 1.0
        self._panel_h = 0
        self._photo: Optional[ImageTk.PhotoImage] = None

        self.root = tk.Tk()
        self.root.title("场地标注工具")
        self.root.geometry("1520x900")
        self.root.configure(bg="#282828")

        self.status_var = tk.StringVar(value="点击左半场或右半场开始标注")
        status = tk.Label(self.root, textvariable=self.status_var, bg="#282828", fg="#dddddd", anchor="w")
        status.pack(fill="x", padx=8, pady=(6, 0))

        self.toolbar = tk.Frame(self.root, bg="#282828", height=PANEL_H)
        self.toolbar.pack(fill="x", padx=8, pady=4)
        self.toolbar.pack_propagate(False)
        self._toolbar_buttons: Dict[str, tk.Button] = {}

        self.canvas = tk.Canvas(self.root, bg="#1a1a1a", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        hint = tk.Label(
            self.root,
            text="1-4选标记 | 左键标注 | 右键清除 | Ctrl+Z撤回 | 完成按钮发送给机器狗 | S保存 | Q退出",
            bg="#282828", fg="#999999", anchor="w",
        )
        hint.pack(fill="x", padx=8, pady=(0, 6))

        self._ros_pub = FieldMarkPublisher()
        self._undo_stack: List[Dict[int, str]] = []
        self._redo_stack: List[Dict[int, str]] = []

        self.canvas.bind("<Button-1>", self._on_left_click)
        self.canvas.bind("<Button-3>", self._on_right_click)
        for key in ("1", "2", "3", "4", "b", "s", "r", "q", "Escape"):
            self.root.bind(f"<KeyPress-{key}>" if key != "Escape" else "<Escape>", self._on_key)
        self.root.bind("<Control-z>", lambda _e: self._undo())
        self.root.bind("<Control-y>", lambda _e: self._redo())
        self.root.bind("<Control-Z>", lambda _e: self._redo())

        self._build_toolbar()

    def _build_toolbar(self) -> None:
        for widget in self.toolbar.winfo_children():
            widget.destroy()
        self._toolbar_buttons.clear()

        if self.mode != "annotate":
            tk.Label(self.toolbar, text="（选场模式下工具栏不可用）", bg="#282828", fg="#888888").pack(side="left", padx=4)
            return

        undo_state = tk.NORMAL if self._undo_stack else tk.DISABLED
        redo_state = tk.NORMAL if self._redo_stack else tk.DISABLED
        tk.Button(
            self.toolbar, text="撤回 Ctrl+Z", command=self._undo,
            state=undo_state, bg="#444444", fg="#ffffff", activebackground="#555555",
        ).pack(side="left", padx=(4, 2), pady=8)
        tk.Button(
            self.toolbar, text="重做 Ctrl+Y", command=self._redo,
            state=redo_state, bg="#444444", fg="#ffffff", activebackground="#555555",
        ).pack(side="left", padx=(2, 8), pady=8)

        tk.Frame(self.toolbar, bg="#666666", width=1).pack(side="left", fill="y", padx=4, pady=8)

        complete_state = tk.NORMAL if len(self.state.placements) == EXPECTED_PLACEMENTS else tk.DISABLED
        tk.Button(
            self.toolbar, text="完成并发送", command=self.complete_and_send,
            state=complete_state, bg="#1a7f37", fg="#ffffff", activebackground="#2ea043",
            font=("", 10, "bold"),
        ).pack(side="right", padx=8, pady=8)

        for idx, (key, label) in enumerate(MARKER_LABELS.items()):
            thumb_arr = cv2.resize(self.markers[key], (56, 56), interpolation=cv2.INTER_AREA)
            thumb = ImageTk.PhotoImage(bgr_to_pil(thumb_arr))
            self.marker_thumbs[key] = thumb

            remaining = MAX_PER_TYPE - count_marker(self.state, key)
            fg = "#44ff44" if remaining > 0 else "#ff4444"
            is_sel = key == self.state.selected_marker
            relief = tk.SUNKEN if is_sel else tk.RAISED

            frame = tk.Frame(self.toolbar, bg="#ffff00" if is_sel else "#555555", padx=2, pady=2)
            frame.pack(side="left", padx=4, pady=4)

            btn = tk.Button(
                frame, image=thumb, command=lambda k=key: self._select_marker(k),
                relief=relief, bg="#333333", activebackground="#444444",
            )
            btn.pack()
            tk.Label(frame, text=f"{idx + 1}.{label} 余{remaining}", bg="#282828", fg=fg, font=("", 8)).pack()
            self._toolbar_buttons[key] = btn

    def _select_marker(self, key: str) -> None:
        self.state.selected_marker = key
        self._build_toolbar()
        self.status_var.set(f"已选择: {MARKER_LABELS[key]}")

    def _snapshot_placements(self) -> Dict[int, str]:
        return dict(self.state.placements)

    def _clear_history(self) -> None:
        self._undo_stack.clear()
        self._redo_stack.clear()

    def _push_undo(self) -> None:
        self._undo_stack.append(self._snapshot_placements())
        self._redo_stack.clear()

    def _apply_placements(self, placements: Dict[int, str], status: str) -> None:
        self.state.placements = dict(placements)
        self._build_toolbar()
        self.refresh()
        self.status_var.set(status)

    def _undo(self) -> bool:
        if self.mode != "annotate" or not self._undo_stack:
            if self.mode == "annotate":
                self.status_var.set("没有可撤回的操作")
            return False
        self._redo_stack.append(self._snapshot_placements())
        prev = self._undo_stack.pop()
        self._apply_placements(prev, "已撤回上一步操作")
        return True

    def _redo(self) -> bool:
        if self.mode != "annotate" or not self._redo_stack:
            if self.mode == "annotate":
                self.status_var.set("没有可重做的操作")
            return False
        self._undo_stack.append(self._snapshot_placements())
        nxt = self._redo_stack.pop()
        self._apply_placements(nxt, "已重做上一步操作")
        return True

    def _try_set_placement(self, box_idx: int, marker: Optional[str]) -> bool:
        """在指定框放置或清除标记，成功修改时返回 True。"""
        current = self.state.placements.get(box_idx)

        if marker is None:
            if box_idx not in self.state.placements:
                return False
            self._push_undo()
            del self.state.placements[box_idx]
            return True

        if current == marker:
            return False

        if count_marker(self.state, marker) >= MAX_PER_TYPE:
            messagebox.showinfo("提示", f"{MARKER_LABELS[marker]} 已用完（最多 {MAX_PER_TYPE} 个）")
            return False

        self._push_undo()
        if box_idx in self.state.placements:
            del self.state.placements[box_idx]
        self.state.placements[box_idx] = marker
        return True

    def _render_side_view(self) -> np.ndarray:
        side = self.state.side
        assert side is not None
        boxes = LEFT_BOXES if side == "left" else RIGHT_BOXES
        crop = LEFT_CROP if side == "left" else RIGHT_CROP
        x1, y1, x2, y2 = crop
        view = self.bg_bgr[y1:y2, x1:x2].copy()

        for i, box in enumerate(boxes):
            bx1, by1, bx2, by2 = box
            lx, ly, rx, ry = bx1 - x1, by1 - y1, bx2 - x1, by2 - y1
            color = (0, 200, 255) if i in self.state.placements else (180, 180, 180)
            cv2.rectangle(view, (lx, ly), (rx, ry), color, 2)

        for i, marker_type in self.state.placements.items():
            box = boxes[i]
            bx1, by1, bx2, by2 = box
            mw, mh = bx2 - bx1, by2 - by1
            resized = cv2.resize(self.markers[marker_type], (mw, mh), interpolation=cv2.INTER_AREA)
            overlay_rgba(view, resized, bx1 - x1, by1 - y1)
        return view

    def _render_select_side(self) -> np.ndarray:
        view = self.bg_bgr.copy()
        h, w = view.shape[:2]
        mid = w // 2
        overlay = view.copy()
        cv2.rectangle(overlay, (0, 0), (mid, h), (255, 180, 0), -1)
        cv2.rectangle(overlay, (mid, 0), (w, h), (0, 180, 255), -1)
        cv2.addWeighted(overlay, 0.15, view, 0.85, 0, view)
        cv2.line(view, (mid, 0), (mid, h), (0, 100, 255), 2)
        cv2.putText(view, "LEFT  Zuo", (w // 4 - 60, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 80, 200), 2)
        cv2.putText(view, "RIGHT  You", (w * 3 // 4 - 80, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (200, 80, 0), 2)
        cv2.putText(view, "Click left or right half", (w // 2 - 180, h - 40), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (50, 50, 50), 2)
        return view

    def _compose_frame(self) -> np.ndarray:
        if self.mode == "select_side":
            img = self._render_select_side()
            max_w = 1200
            scale = min(1.0, max_w / img.shape[1])
            if scale < 1.0:
                img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            self._display_scale = scale
            self._panel_h = 0
            return img

        view = self._render_side_view()
        scale = ANNOTATE_TARGET_WIDTH / view.shape[1]
        if abs(scale - 1.0) > 1e-3:
            interp = cv2.INTER_LINEAR if scale > 1.0 else cv2.INTER_AREA
            view = cv2.resize(view, None, fx=scale, fy=scale, interpolation=interp)
        self._display_scale = scale
        self._panel_h = 0
        return view

    def refresh(self) -> None:
        frame = self._compose_frame()
        pil_img = bgr_to_pil(frame)
        self._photo = ImageTk.PhotoImage(pil_img)
        self.canvas.delete("all")
        self.canvas.config(width=pil_img.width, height=pil_img.height)
        self.canvas.create_image(0, 0, anchor="nw", image=self._photo)

    def _on_left_click(self, event: tk.Event) -> None:
        x, y = event.x, event.y
        if self.mode == "select_side":
            orig_x = x / self._display_scale
            mid = self.bg_bgr.shape[1] / 2
            self.state.side = "left" if orig_x < mid else "right"
            self.state.placements.clear()
            self._clear_history()
            self.mode = "annotate"
            side_text = "左半场" if self.state.side == "left" else "右半场"
            self.status_var.set(f"当前: {side_text} | 选择标记后点击白色框标注")
            self._build_toolbar()
            self.refresh()
            return

        boxes = LEFT_BOXES if self.state.side == "left" else RIGHT_BOXES
        crop = LEFT_CROP if self.state.side == "left" else RIGHT_CROP
        box_idx = hit_box(boxes, crop, self._display_scale, x, y, self._panel_h)
        if box_idx is None:
            return

        if self._try_set_placement(box_idx, self.state.selected_marker):
            self._build_toolbar()
            self.refresh()

    def _on_right_click(self, event: tk.Event) -> None:
        if self.mode != "annotate":
            return
        boxes = LEFT_BOXES if self.state.side == "left" else RIGHT_BOXES
        crop = LEFT_CROP if self.state.side == "left" else RIGHT_CROP
        box_idx = hit_box(boxes, crop, self._display_scale, event.x, event.y, self._panel_h)
        if box_idx is not None and self._try_set_placement(box_idx, None):
            self._build_toolbar()
            self.refresh()

    def _on_key(self, event: tk.Event) -> None:
        key = event.keysym
        if key in ("q", "Escape"):
            self._on_close()
            return
        if self.mode != "annotate":
            return
        if key in MARKER_KEYS:
            self._select_marker(MARKER_KEYS[key])
        elif key == "b":
            self.mode = "select_side"
            self.state.side = None
            self.state.placements.clear()
            self._clear_history()
            self.status_var.set("点击左半场或右半场开始标注")
            self._build_toolbar()
            self.refresh()
        elif key == "r":
            if self.state.placements:
                self._push_undo()
            self.state.placements.clear()
            self._build_toolbar()
            self.refresh()
            self.status_var.set("已重置所有标注（Ctrl+Z 可撤回）")
        elif key == "s" and self.state.side:
            self.save()

    def _build_result_payload(self) -> list[int]:
        return build_slot_array(self.state.placements)

    def complete_and_send(self) -> None:
        if self.mode != "annotate" or not self.state.side:
            return

        err = validate_placements(self.state.placements)
        if err:
            if not messagebox.askyesno("标注未完成", f"{err}\n仍要发送给机器狗吗？"):
                return

        self.save(silent=True)
        slots = self._build_result_payload()

        ros_ok = False
        if self._ros_pub.available:
            ros_ok = self._ros_pub.publish(slots)

        side_text = "左半场" if self.state.side == "left" else "右半场"
        if ros_ok:
            print(f"[annotate] {side_text} 已发送到 {TOPIC_NAME}: {slots}", flush=True)
        elif self._ros_pub.available:
            print(f"[annotate] ROS 发布失败，标注已保存到 output/: {slots}", flush=True)
        else:
            print(
                f"[annotate] ROS 不可用，标注已保存到 output/: {slots}\n"
                f"  可运行: python3 publish_annotation.py output/annotation_{self.state.side}.json",
                flush=True,
            )
        self._shutdown_and_exit()

    def save(self, silent: bool = False) -> None:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        side = self.state.side
        boxes = LEFT_BOXES if side == "left" else RIGHT_BOXES
        data = {
            "side": side,
            "slots": build_slot_array(self.state.placements),
            "placements": [
                {"box_index": idx, "marker": marker, "box": list(boxes[idx]), "center": box_center(boxes[idx])}
                for idx, marker in sorted(self.state.placements.items())
            ],
        }
        json_path = OUTPUT_DIR / f"annotation_{side}.json"
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        img_path = OUTPUT_DIR / f"annotation_{side}.png"
        cv2.imwrite(str(img_path), self._render_side_view())
        if not silent:
            messagebox.showinfo("保存成功", f"已保存:\n{json_path}\n{img_path}")

    def _shutdown_and_exit(self) -> None:
        self._ros_pub.shutdown()
        self.root.quit()

    def _on_close(self) -> None:
        self._shutdown_and_exit()

    def run(self) -> None:
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.refresh()
        self.root.mainloop()
        try:
            if self.root.winfo_exists():
                self.root.destroy()
        except tk.TclError:
            pass


def main() -> None:
    FieldAnnotator().run()


if __name__ == "__main__":
    main()
