#!/usr/bin/env python3
"""
机器狗端：同时订阅标注与计算题答案。

  /field_markers/map          -> [0, 1, 2, 3, 0, 2, 1, 3]   仅 8 位数组
  /field_markers/math_answer  -> 2                            仅 mod 4 数字 0-3

用法:
    source /opt/ros/humble/setup.bash
    python3 mission_topics_receiver.py
"""

from __future__ import annotations

import json

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

from mark_protocol import TOPIC_MATH_ANSWER, TOPIC_NAME, parse_math_answer, parse_slot_array


class MissionTopicsReceiver(Node):
    def __init__(self) -> None:
        super().__init__("mission_topics_receiver")
        self.slots: list[int] | None = None
        self.answer: int | None = None

        self.create_subscription(String, TOPIC_NAME, self._on_map, 10)
        self.create_subscription(String, TOPIC_MATH_ANSWER, self._on_answer, 10)
        self.get_logger().info(f"订阅标注数组: {TOPIC_NAME}")
        self.get_logger().info(f"订阅算题答案(0-3): {TOPIC_MATH_ANSWER}")

    def _on_map(self, msg: String) -> None:
        try:
            raw = json.loads(msg.data)
        except json.JSONDecodeError as exc:
            self.get_logger().error(f"标注 JSON 解析失败: {exc}")
            return

        slots = parse_slot_array(raw)
        if slots is None:
            self.get_logger().error(f"需要长度 8 的数组，收到: {msg.data}")
            return

        self.slots = slots
        self.get_logger().info(f"[map] {slots}")
        self._try_ready()

    def _on_answer(self, msg: String) -> None:
        try:
            raw = json.loads(msg.data)
        except json.JSONDecodeError as exc:
            self.get_logger().error(f"答案 JSON 解析失败: {exc}")
            return

        answer = parse_math_answer(raw)
        if answer is None:
            self.get_logger().error(f"需要 0-3 的数字，收到: {msg.data}")
            return

        self.answer = answer
        self.get_logger().info(f"[math] {answer}")
        self._try_ready()

    def _try_ready(self) -> None:
        if self.slots is None or self.answer is None:
            return
        self.get_logger().info(f"[ready] slots={self.slots}, answer={self.answer}")
        self.on_mission_ready(self.slots, self.answer)

    def on_mission_ready(self, slots: list[int], answer: int) -> None:
        """
        标注与答案都到齐后回调。
        slots: 长度 8 的数组，如 [0, 1, 2, 3, 0, 2, 1, 3]
        answer: mod 4 结果，0 / 1 / 2 / 3 之一
        """
        pass


def main() -> None:
    rclpy.init()
    node = MissionTopicsReceiver()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
