"""场地标注与计算题答案的 ROS 话题协议（与主工程 CalculateMath/mark 格式一致）。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

TOPIC_NAME = "/field_markers/map"
TOPIC_MATH_ANSWER = "/field_markers/math_answer"

MARKER_IDS = {
    "instrument": 0,
    "tool": 1,
    "food": 2,
    "medicine": 3,
}

MARKER_NAMES_ZH = {
    "instrument": "仪器",
    "tool": "工具",
    "food": "食品",
    "medicine": "药品",
}

MARKER_FROM_ID = {v: k for k, v in MARKER_IDS.items()}

EXPECTED_PLACEMENTS = 8
MAX_PER_TYPE = 2
EMPTY_SLOT = -1


def box_row_col(box_index: int) -> Tuple[int, int]:
    return box_index // 4, box_index % 4


def build_slot_array(placements: Dict[int, str]) -> List[int]:
    """
    生成 8 位标注数组（发布到 /field_markers/map 的格式）。
    下标 0-7 对应白框编号，值为标记编号 0-3。
    """
    slots = [EMPTY_SLOT] * EXPECTED_PLACEMENTS
    for box_index, marker in placements.items():
        if 0 <= box_index < EXPECTED_PLACEMENTS:
            slots[box_index] = MARKER_IDS[marker]
    return slots


def parse_slot_array(raw: object) -> Optional[List[int]]:
    """解析话题收到的 JSON 数组。"""
    if not isinstance(raw, list) or len(raw) != EXPECTED_PLACEMENTS:
        return None
    try:
        return [int(x) for x in raw]
    except (TypeError, ValueError):
        return None


def parse_math_answer(raw: object) -> Optional[int]:
    """
    解析 /field_markers/math_answer 话题 JSON。
    cal_12dog 发布格式：单个数字 0-3（mod 4 结果）。
    兼容旧格式：{"answer": 0-3, ...}
    """
    if isinstance(raw, int) and raw in (0, 1, 2, 3):
        return raw
    if isinstance(raw, float) and raw in (0.0, 1.0, 2.0, 3.0):
        return int(raw)
    if isinstance(raw, dict):
        answer = raw.get("answer")
        if answer in (0, 1, 2, 3):
            return int(answer)
    return None


def build_map_payload(
    side: str,
    placements: Dict[int, str],
    boxes: List[Tuple[int, int, int, int]],
    *,
    complete: bool = True,
) -> Dict[str, Any]:
    """本地保存/调试用的详细 JSON（不用于 ROS 话题发布）。"""
    placement_list: List[Dict[str, Any]] = []
    summary: Dict[str, List[int]] = {key: [] for key in MARKER_IDS}

    for box_index in sorted(placements):
        marker = placements[box_index]
        row, col = box_row_col(box_index)
        x1, y1, x2, y2 = boxes[box_index]
        center = [(x1 + x2) // 2, (y1 + y2) // 2]
        placement_list.append(
            {
                "box_index": box_index,
                "row": row,
                "col": col,
                "marker": marker,
                "marker_id": MARKER_IDS[marker],
                "marker_name_zh": MARKER_NAMES_ZH[marker],
                "box": [x1, y1, x2, y2],
                "center": center,
            }
        )
        summary[marker].append(box_index)

    return {
        "side": side,
        "complete": complete,
        "placement_count": len(placement_list),
        "expected_count": EXPECTED_PLACEMENTS,
        "placements": placement_list,
        "marker_summary": summary,
        "slots": build_slot_array(placements),
    }


def validate_placements(placements: Dict[int, str]) -> Optional[str]:
    """返回 None 表示通过，否则返回错误说明。"""
    if len(placements) != EXPECTED_PLACEMENTS:
        return f"当前标注 {len(placements)} 个，需要 {EXPECTED_PLACEMENTS} 个"

    counts = {key: 0 for key in MARKER_IDS}
    for marker in placements.values():
        if marker not in counts:
            return f"未知标记类型: {marker}"
        counts[marker] += 1

    for marker, count in counts.items():
        if count != MAX_PER_TYPE:
            return f"{MARKER_NAMES_ZH[marker]} 需要 {MAX_PER_TYPE} 个，当前 {count} 个"
    return None


def slots_from_saved_json(data: dict[str, Any]) -> Optional[List[int]]:
    """从 output/annotation_*.json 解析 8 位布局数组。"""
    if isinstance(data.get("slots"), list):
        slots = parse_slot_array(data["slots"])
        if slots is not None:
            return slots

    placements = data.get("placements")
    if not isinstance(placements, list):
        return None
    mapping: Dict[int, str] = {}
    for item in placements:
        if not isinstance(item, dict):
            return None
        box_index = item.get("box_index")
        marker = item.get("marker")
        if not isinstance(box_index, int) or marker not in MARKER_IDS:
            return None
        mapping[box_index] = marker
    return build_slot_array(mapping)
