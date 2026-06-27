# 场地标注与机器狗通信说明

本目录提供场地标注 GUI，并通过 **ROS 2 话题** 将标注结果发送给机器狗。

---

## 目录结构

```
mark/
├── annotate_field.py          # 标注 GUI（主程序）
├── mark_protocol.py           # 通信协议与 JSON 打包
├── ros_publisher.py           # ROS2 发布端封装
├── field_marker_receiver.py   # 机器狗端接收脚本
├── publish_annotation.py      # 从 JSON 文件手动发布（备用）
├── ros2/field_mark_bridge/    # 可 colcon 编译的 ROS2 包
├── figures/                   # 场地底图与标记图标
└── output/                    # 保存的标注结果
```

---

## 环境准备

### 标注端（Windows / Linux 均可）

```bash
cd 12dog/mark
pip install -r requirements.txt
```

依赖：`opencv-python-headless`、`numpy`、`Pillow`。GUI 使用 Python 自带的 `tkinter`。

### 通信端（需要 ROS 2）

机器狗栈使用 **ROS 2 Humble**。标注端发布话题时需要：

```bash
source /opt/ros/humble/setup.bash
pip install rclpy
```

若标注电脑未安装 ROS 2，可先在本地完成标注并保存 JSON，再到机器狗端用 `publish_annotation.py` 补发。

---

## 标注流程

```bash
python annotate_field.py
```

1. 点击 **左半场** 或 **右半场** 进入标注
2. 按 `1`~`4` 或点击工具栏图标选择标记类型
3. **左键** 点击白色框放置标记，**右键** 清除
4. 每种标记最多 **2 个**，共 **8 个** 白框
5. 标满 8 个后，点击 **「完成并发送」** 将结果发给机器狗

### 快捷键

| 按键 | 功能 |
|------|------|
| `1` `2` `3` `4` | 选择标记（仪器 / 工具 / 食品 / 药品） |
| `Ctrl+Z` | 撤回 |
| `Ctrl+Y` | 重做 |
| `S` | 仅保存到 `output/`（不发送） |
| `B` | 返回选场 |
| `R` | 重置当前标注 |
| `Q` / `Esc` | 退出 |

---

## 通信协议

### 话题信息

| 项目 | 值 |
|------|-----|
| 话题名 | `/field_markers/map` |
| 消息类型 | `std_msgs/msg/String` |
| 载荷格式 | UTF-8 JSON 字符串 |

### 标记 ID 对照

| marker 字段 | marker_id | 中文 | 图标文件 |
|-------------|-----------|------|----------|
| `instrument` | 1 | 仪器 | `figures/blue_instrument.png` |
| `tool` | 2 | 工具 | `figures/gray_tool.png` |
| `food` | 3 | 食品 | `figures/green_food.png` |
| `medicine` | 4 | 药品 | `figures/red_medicine.png` |

### 白框索引（box_index）

每个半场 8 个白框，按 **行优先** 编号（0~7）：

```
行0:  [0] [1] [2] [3]
行1:  [4] [5] [6] [7]
```

### JSON 载荷示例

点击「完成并发送」后，发布到话题的 JSON 形如：

```json
{
  "side": "left",
  "complete": true,
  "placement_count": 8,
  "expected_count": 8,
  "placements": [
    {
      "box_index": 0,
      "row": 0,
      "col": 0,
      "marker": "instrument",
      "marker_id": 1,
      "marker_name_zh": "仪器",
      "box": [256, 525, 289, 559],
      "center": [272, 542]
    }
  ],
  "marker_summary": {
    "instrument": [0, 1],
    "tool": [2, 3],
    "food": [4, 5],
    "medicine": [6, 7]
  }
}
```

| 字段 | 说明 |
|------|------|
| `side` | `"left"` 或 `"right"` |
| `complete` | 是否为完成发送 |
| `placement_count` | 当前标注数量 |
| `placements` | 每个白框的详细标注 |
| `marker_summary` | 按标记类型汇总的框索引列表 |

本地保存的 `output/annotation_*.json` 为简化格式，不含 `marker_id`、`marker_summary` 等通信字段；发送时会由 `mark_protocol.py` 自动补全。

---

## 联调步骤

### 第一步：机器狗端启动接收

在机器狗 ROS 2 环境中执行（**先启动接收端**）：

```bash
cd ~/RC_vision_2026/12dog/mark
source /opt/ros/humble/setup.bash
python3 field_marker_receiver.py
```

看到 `等待标注结果，订阅话题: /field_markers/map` 即表示就绪。

### 第二步：标注端完成标注并发送

```bash
python annotate_field.py
```

标注完成后点击 **「完成并发送」**。机器狗端终端应打印类似：

```
[INFO] 收到标注: 半场=left, 数量=8, complete=True
[INFO]   框[0] 行0列0 -> 仪器(instrument, id=1) center=[272, 542]
...
```

### 第三步：确认话题（可选）

```bash
ros2 topic echo /field_markers/map
ros2 topic info /field_markers/map
```

---

## 机器狗端接入业务逻辑

在 `field_marker_receiver.py` 中修改 `_handle_map()`：

```python
def _handle_map(self, data: dict) -> None:
    side = data["side"]
    for item in data["placements"]:
        box_index = item["box_index"]
        marker_id = item["marker_id"]
        center = item["center"]
        # TODO: 根据 box_index / marker_id 驱动机器狗任务
```

若使用 ROS2 包，修改 `ros2/field_mark_bridge/field_mark_bridge/receiver_node.py` 中的 `on_map_received()`。

---

## 其他使用方式

### 方式一：ROS2 包安装（推荐长期部署）

```bash
cd ~/RC_vision_2026/12dog/mark/ros2/field_mark_bridge
colcon build --packages-select field_mark_bridge
source install/setup.bash
ros2 run field_mark_bridge field_marker_receiver
```

### 方式二：从 JSON 文件补发

标注端无 ROS 2 时，可先保存 JSON，再在机器狗端发布：

```bash
python3 publish_annotation.py output/annotation_left.json
```

### 方式三：命令行监听

```bash
ros2 topic echo /field_markers/map
```

---

## 网络与多机通信

标注电脑与机器狗不在同一台机器时，需配置 ROS 2 域与网络：

1. 两台机器安装相同 ROS 2 版本（Humble）
2. 设置相同 `ROS_DOMAIN_ID`（默认 0）：

   ```bash
   export ROS_DOMAIN_ID=0
   ```

3. 确保同一局域网，防火墙放行 DDS 端口
4. 用 `ros2 topic list` 确认能看到 `/field_markers/map`

---

## 常见问题

### 1. 点击「完成并发送」提示 ROS2 不可用

本机未安装 `rclpy` 或未 `source` ROS 环境。标注仍会保存到 `output/`，可在机器狗端用 `publish_annotation.py` 补发。

### 2. 机器狗端收不到消息

- 确认接收端已先启动
- 确认 `ROS_DOMAIN_ID` 一致
- 用 `ros2 topic list` 检查话题是否存在
- 确认发布端与订阅端在同一 ROS 2 域

### 3. 「完成并发送」按钮为灰色

需标满 **8 个**白框后按钮才可用。也可在未标满时通过弹窗确认强制发送。

### 4. 关闭窗口报错

已处理；若仍出现 `application has been destroyed`，可忽略，不影响已保存和已发送的结果。

---

## 相关文件

| 文件 | 作用 |
|------|------|
| `annotate_field.py` | GUI + 「完成并发送」 |
| `mark_protocol.py` | 话题名、标记 ID、JSON 协议 |
| `ros_publisher.py` | 发布到 `/field_markers/map` |
| `field_marker_receiver.py` | 机器狗端订阅与解析 |
| `publish_annotation.py` | 离线 JSON 补发工具 |
