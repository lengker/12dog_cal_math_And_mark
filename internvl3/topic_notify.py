"""
cal_12dog 独立版：识别完成后发布计算题答案到 ROS 话题。

话题: /field_markers/math_answer
格式: 单个 JSON 数字 0-3（mod 4 结果），例如 2
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

MARK_ROOT = Path(__file__).resolve().parents[1] / "mark"
if str(MARK_ROOT) not in sys.path:
    sys.path.insert(0, str(MARK_ROOT))

from mark_protocol import TOPIC_MATH_ANSWER  # noqa: E402
from ros_publisher import MathAnswerPublisher  # noqa: E402


def send_math_answer(
    answer: int,
    raw_expr: object | None = None,
    *,
    ros: bool = True,
) -> bool:
    """发布 mod 4 后的答案到 ROS 话题。"""
    if not ros:
        return False

    pub = MathAnswerPublisher()
    if not pub.available:
        print(f"[topic] ROS 不可用: {pub.error}", flush=True)
        return False

    ok = pub.publish(answer, raw_expr=raw_expr)
    pub.shutdown()
    return ok


def publish_math_answer_once(answer: int, raw_expr: object | None = None) -> bool:
    """不长期占用节点，发一条即退（供 webcam 调用）。"""
    try:
        import rclpy
        from std_msgs.msg import String
    except ImportError:
        print("[topic] 未安装 rclpy，跳过 ROS 发布", flush=True)
        return False

    own_init = False
    node = None
    try:
        if not rclpy.ok():
            rclpy.init()
            own_init = True
        node = rclpy.create_node("cal12dog_math_answer_once")
        pub = node.create_publisher(String, TOPIC_MATH_ANSWER, 10)
        msg = String()
        msg.data = json.dumps(int(answer))
        pub.publish(msg)
        rclpy.spin_once(node, timeout_sec=0.05)
        print(f"[topic] 已发布 {TOPIC_MATH_ANSWER}: {answer}", flush=True)
        return True
    except Exception as exc:
        print(f"[topic] ROS 发布失败: {exc}", flush=True)
        return False
    finally:
        if node is not None:
            node.destroy_node()
        if own_init:
            try:
                rclpy.shutdown()
            except Exception:
                pass
