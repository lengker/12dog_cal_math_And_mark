#!/usr/bin/env python3
"""
机器狗端：订阅 /field_markers/math_answer。

消息格式: 单个 JSON 数字 0-3（mod 4 结果），例如 2

用法:
    source /opt/ros/humble/setup.bash
    python3 math_answer_receiver.py
"""

from __future__ import annotations

import json

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

from mark_protocol import TOPIC_MATH_ANSWER, parse_math_answer


class MathAnswerReceiver(Node):
    def __init__(self) -> None:
        super().__init__("math_answer_receiver")
        self.create_subscription(String, TOPIC_MATH_ANSWER, self._on_answer, 10)
        self.answer: int | None = None
        self.get_logger().info(f"等待算题答案(0-3)，订阅: {TOPIC_MATH_ANSWER}")

    def _on_answer(self, msg: String) -> None:
        try:
            raw = json.loads(msg.data)
        except json.JSONDecodeError as exc:
            self.get_logger().error(f"JSON 解析失败: {exc}")
            return

        answer = parse_math_answer(raw)
        if answer is None:
            self.get_logger().error(f"需要 0-3 的数字，收到: {msg.data}")
            return

        self.answer = answer
        self.get_logger().info(f"收到答案: {answer}")
        self.on_answer(answer)

    def on_answer(self, answer: int) -> None:
        """在此接入业务逻辑。answer 为 mod 4 结果 0-3。"""
        pass


def main() -> None:
    rclpy.init()
    node = MathAnswerReceiver()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
