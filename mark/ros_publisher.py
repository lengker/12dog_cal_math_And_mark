"""ROS2 发布端（与主工程 CalculateMath/mark 格式一致）。"""

from __future__ import annotations

import json
from typing import List, Optional

from mark_protocol import TOPIC_MATH_ANSWER, TOPIC_NAME


class FieldMarkPublisher:
    """发布 8 位标注数组到 /field_markers/map。"""

    def __init__(self, topic: str = TOPIC_NAME) -> None:
        self.topic = topic
        self._node = None
        self._publisher = None
        self.available = False
        self._error: Optional[str] = None

        try:
            import rclpy
            from std_msgs.msg import String

            if not rclpy.ok():
                rclpy.init()
            self._node = rclpy.create_node("field_mark_publisher")
            self._publisher = self._node.create_publisher(String, topic, 10)
            self._String = String
            self.available = True
        except Exception as exc:  # noqa: BLE001
            self._error = str(exc)

    @property
    def error(self) -> Optional[str]:
        return self._error

    def publish(self, slots: List[int]) -> bool:
        if not self.available or self._publisher is None:
            return False
        msg = self._String()
        msg.data = json.dumps(slots)
        self._publisher.publish(msg)
        if self._node is not None:
            self._node.get_logger().info(f"已发布标注到 {self.topic}: {slots}")
        return True

    def shutdown(self) -> None:
        if self._node is not None:
            self._node.destroy_node()
            self._node = None


class MathAnswerPublisher:
    """发布计算题答案到 /field_markers/math_answer。"""

    def __init__(self, topic: str = TOPIC_MATH_ANSWER) -> None:
        self.topic = topic
        self._node = None
        self._publisher = None
        self.available = False
        self._error: Optional[str] = None

        try:
            import rclpy
            from std_msgs.msg import String

            if not rclpy.ok():
                rclpy.init()
            self._node = rclpy.create_node("math_answer_publisher")
            self._publisher = self._node.create_publisher(String, topic, 10)
            self._String = String
            self.available = True
        except Exception as exc:  # noqa: BLE001
            self._error = str(exc)

    @property
    def error(self) -> Optional[str]:
        return self._error

    def publish(self, answer: int, raw_expr: object | None = None) -> bool:
        if not self.available or self._publisher is None:
            return False
        msg = self._String()
        # 仅发布 mod 4 结果：单个数字 0-3
        msg.data = json.dumps(int(answer))
        self._publisher.publish(msg)
        if self._node is not None:
            self._node.get_logger().info(f"已发布计算题答案到 {self.topic}: {answer}")
        return True

    def shutdown(self) -> None:
        if self._node is not None:
            self._node.destroy_node()
            self._node = None
