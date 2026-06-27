#!/usr/bin/env bash
set -euo pipefail

##############################################################################
# InternVL3 Math Recognition - Ubuntu 一键部署脚本
# 在新 Ubuntu 机器上执行此脚本，自动配置完整的运行环境
##############################################################################

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=========================================="
echo "InternVL3 Math Recognition 部署脚本"
echo "=========================================="
echo ""

# 检查 Python
echo "[1/6] 检查 Python..."
if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] 未找到 Python 3"
  echo "请先安装：sudo apt install python3 python3-pip python3-venv"
  exit 1
fi
PYTHON_VERSION=$(python3 --version | awk '{print $2}')
echo "✓ Python 版本：$PYTHON_VERSION"

# 升级 pip
echo ""
echo "[2/6] 升级 pip..."
python3 -m pip install --upgrade pip setuptools wheel >/dev/null 2>&1 || true
echo "✓ pip 已升级"

# 检查或创建虚拟环境
echo ""
echo "[3/6] 准备虚拟环境..."
VENV_DIR="$SCRIPT_DIR/calculate"
if [[ ! -d "$VENV_DIR" ]]; then
  echo "创建虚拟环境..."
  python3 -m venv "$VENV_DIR"
fi
# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"
echo "✓ 虚拟环境已激活：$VENV_DIR"

# 升级虚拟环境 pip
python3 -m pip install --upgrade pip setuptools wheel >/dev/null 2>&1

# 检测 GPU 并安装对应版本的 PyTorch
echo ""
echo "[4/6] 安装 PyTorch..."
if command -v nvidia-smi >/dev/null 2>&1; then
  echo "检测到 NVIDIA GPU，安装 CUDA 12.4 版本 PyTorch..."
  python3 -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124 -q
  echo "✓ GPU 版 PyTorch 已安装"
else
  echo "未检测到 NVIDIA GPU，安装 CPU 版本 PyTorch..."
  python3 -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu -q
  echo "✓ CPU 版 PyTorch 已安装"
fi

# 安装项目依赖
echo ""
echo "[5/6] 安装项目依赖..."
cat > "$SCRIPT_DIR/requirements_deploy.txt" <<'EOF'
transformers>=4.37.2,<5
accelerate
opencv-python
pillow
numpy
einops
timm
EOF
python3 -m pip install -r requirements_deploy.txt -q
echo "✓ 项目依赖已安装"

# 验证安装
echo ""
echo "[6/6] 验证安装..."
python3 - <<'VERIFY' || (echo "❌ 验证失败"; exit 1)
import sys
try:
    import torch
    import transformers
    import cv2
    import numpy
    import einops
    import timm
    print(f"✓ PyTorch: {torch.__version__}")
    print(f"✓ Transformers: {transformers.__version__}")
    print(f"✓ OpenCV: {cv2.__version__}")
    print(f"✓ CUDA 可用: {torch.cuda.is_available()}")
except ImportError as e:
    print(f"❌ 导入失败: {e}")
    sys.exit(1)
VERIFY

echo ""
echo "=========================================="
echo "✓ 部署完成！"
echo "=========================================="
echo ""
echo "使用方法："
echo ""
echo "1. 激活虚拟环境（每次运行前）："
echo "   source $VENV_DIR/bin/activate"
echo ""
echo "2. 识别图片中的算式（仅输出答案）："
echo "   python math_recognition_image.py <image_path>"
echo ""
echo "3. 显示详细信息："
echo "   python math_recognition_image.py <image_path> --show-response"
echo ""
echo "4. 也可以直接运行（不需要激活虚拟环境）："
echo "   $VENV_DIR/bin/python math_recognition_image.py <image_path>"
echo ""
echo "示例："
echo "   python math_recognition_image.py test_math.jpg"
echo "   $VENV_DIR/bin/python math_recognition_image.py /path/to/image.png"
echo ""
