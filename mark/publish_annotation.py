#!/usr/bin/env python3
"""从 JSON 文件发布标注结果到 ROS2 话题（8 位 slots 数组格式）。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from mark_protocol import TOPIC_NAME, slots_from_saved_json
from ros_publisher import FieldMarkPublisher


def main() -> None:
    parser = argparse.ArgumentParser(description="发布场地标注到 /field_markers/map")
    parser.add_argument("json_file", type=Path, help="annotation_left.json 或 annotation_right.json")
    parser.add_argument("--topic", default=TOPIC_NAME, help="ROS2 话题名")
    args = parser.parse_args()

    with open(args.json_file, encoding="utf-8") as f:
        saved = json.load(f)

    slots = slots_from_saved_json(saved)
    if slots is None:
        raise SystemExit("JSON 中无法解析 8 位 slots 数组")

    pub = FieldMarkPublisher(topic=args.topic)
    if not pub.available:
        raise SystemExit(f"ROS2 不可用: {pub.error}")

    if not pub.publish(slots):
        raise SystemExit("发布失败")
    print(f"已发布到 {args.topic}: {slots}")
    pub.shutdown()


if __name__ == "__main__":
    main()
