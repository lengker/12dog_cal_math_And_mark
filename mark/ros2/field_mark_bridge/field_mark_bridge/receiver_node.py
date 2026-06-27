#!/usr/bin/env python3
"""机器狗端 ROS2 节点：订阅 /field_markers/map（8 位 slots 数组格式）。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

MARK_ROOT = Path(__file__).resolve().parents[3]
if str(MARK_ROOT) not in sys.path:
    sys.path.insert(0, str(MARK_ROOT))

from mark_protocol import MARKER_FROM_ID, MARKER_NAMES_ZH, TOPIC_NAME, parse_slot_array  # noqa: E402


class FieldMarkerReceiver(Node):
    def __init__(self) -> None:
        super().__init__("field_marker_receiver")
        self.create_subscription(String, TOPIC_NAME, self._on_map, 10)
        self.latest_slots: list[int] | None = None
        self.get_logger().info(f"等待标注结果，订阅话题: {TOPIC_NAME}")

    def _on_map(self, msg: String) -> None:
        try:
            raw = json.loads(msg.data)
        except json.JSONDecodeError as exc:
            self.get_logger().error(f"JSON 解析失败: {exc}")
            return

        slots = parse_slot_array(raw)
        if slots is None:
            self.get_logger().error(f"消息格式错误，需要长度 8 的数组: {msg.data}")
            return

        self.latest_slots = slots
        self.get_logger().info(f"收到标注数组: {slots}")
        for box_index, marker_id in enumerate(slots):
            marker_key = MARKER_FROM_ID.get(marker_id, "?")
            name_zh = MARKER_NAMES_ZH.get(marker_key, "?")
            self.get_logger().info(f"  位[{box_index}] -> {marker_id} ({name_zh})")

        self.on_map_received(slots)

    def on_map_received(self, slots: list[int]) -> None:
        """在此接入机器狗任务逻辑。"""
        pass


def main() -> None:
    rclpy.init()
    node = FieldMarkerReceiver()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
