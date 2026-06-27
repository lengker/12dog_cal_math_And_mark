import argparse
import ast
import os
import operator as op
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

INTERNVL3_ROOT = Path(__file__).resolve().parent

if os.path.isdir("/usr/share/fonts/truetype/dejavu"):
    os.environ.setdefault("QT_QPA_FONTDIR", "/usr/share/fonts/truetype/dejavu")

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import AutoModel, AutoTokenizer


MODEL_PATH = "."
SPEECH_ASSET_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "speech_assets")

IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)


def build_model(model_path: str = MODEL_PATH):
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    dtype = torch.bfloat16 if device.type == "cuda" else torch.float32

    tokenizer = AutoTokenizer.from_pretrained(
        model_path,
        trust_remote_code=True,
        fix_mistral_regex=True,
    )
    load_kwargs = {
        "low_cpu_mem_usage": True,
        "trust_remote_code": True,
        "dtype": dtype,
    }
    if device.type == "cuda":
        load_kwargs["use_flash_attn"] = True
    model = AutoModel.from_pretrained(model_path, **load_kwargs).eval().to(device)
    return model, tokenizer, device, dtype


def load_frame(frame_bgr: np.ndarray, input_size: int = 448):
    frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    image = Image.fromarray(frame_rgb).convert("RGB")
    image = image.resize((input_size, input_size), Image.Resampling.BICUBIC)

    arr = np.asarray(image, dtype=np.float32) / 255.0
    mean = np.array(IMAGENET_MEAN, dtype=np.float32)
    std = np.array(IMAGENET_STD, dtype=np.float32)
    arr = (arr - mean) / std
    arr = np.transpose(arr, (2, 0, 1))
    return torch.from_numpy(arr).unsqueeze(0)


_ALLOWED_OPS = {
    ast.Add: op.add,
    ast.Sub: op.sub,
    ast.Mult: op.mul,
    ast.Div: op.truediv,
    ast.FloorDiv: op.floordiv,
    ast.Pow: op.pow,
    ast.USub: op.neg,
    ast.UAdd: op.pos,
}


def safe_eval(expr: str) -> Optional[float]:
    expr = expr.strip().replace("×", "*").replace("÷", "/").replace("＝", "=")
    expr = expr.rstrip("=")
    try:
        node = ast.parse(expr, mode="eval")
    except SyntaxError:
        return None

    def _eval(n):
        if isinstance(n, ast.Expression):
            return _eval(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _ALLOWED_OPS:
            return _ALLOWED_OPS[type(n.op)](_eval(n.left), _eval(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _ALLOWED_OPS:
            return _ALLOWED_OPS[type(n.op)](_eval(n.operand))
        raise ValueError("unsupported expression")

    try:
        return _eval(node)
    except Exception:
        return None


def extract_expression(text: str) -> Optional[str]:
    text = text.strip()
    patterns = [
        r"[-+*/×÷()\d\.\s]+=?",
        r"\d+\s*[-+*/×÷]\s*\d+(?:\s*[-+*/×÷]\s*\d+)*\s*=?",
    ]
    for pattern in patterns:
        m = re.search(pattern, text)
        if m:
            expr = m.group(0).strip()
            if any(ch.isdigit() for ch in expr):
                return expr
    return None

def speak_result(result: int | float, enabled: bool = True) -> bool:
    if not enabled:
        return False

    number_word_map = {
        0: "零",
        1: "一",
        2: "二",
        3: "三",
    }

    numeric_result = int(result) if isinstance(result, float) and result.is_integer() else int(result)
    text = number_word_map.get(numeric_result, str(numeric_result))
    audio_path = os.path.join(SPEECH_ASSET_DIR, f"{numeric_result}.wav")

    if os.path.isfile(audio_path):
        if sys.platform.startswith("win"):
            try:
                import winsound

                winsound.PlaySound(audio_path, winsound.SND_FILENAME)
                return True
            except Exception:
                pass
        else:
            for cmd in (["paplay", audio_path], ["aplay", "-q", audio_path]):
                try:
                    completed = subprocess.run(cmd, check=False, capture_output=True, text=True)
                    if completed.returncode == 0:
                        return True
                except FileNotFoundError:
                    continue

    try:
        import pyttsx3

        engine = pyttsx3.init()
        voices = engine.getProperty("voices") or []
        mandarin_voice = next(
            (
                voice
                for voice in voices
                if str(getattr(voice, "id", "")).lower() == "sit/cmn"
            ),
            None,
        )
        if mandarin_voice is None:
            for voice in voices:
                voice_name = str(getattr(voice, "name", "")).lower()
                voice_lang = str(getattr(voice, "languages", "")).lower()
                voice_id = str(getattr(voice, "id", "")).lower()
                voice_info = " ".join((voice_name, voice_lang, voice_id))
                if any(
                    marker in voice_info
                    for marker in ("mandarin", "cmn", "zh-cn", "zh_cn")
                ):
                    mandarin_voice = voice
                    break
        if mandarin_voice is not None:
            engine.setProperty("voice", mandarin_voice.id)

        engine.setProperty("rate", 90)
        engine.setProperty("volume", 1.0)
        engine.setProperty("pitch", 55)
        engine.say(" ")
        engine.say(text)
        engine.runAndWait()
        return True
    except Exception:
        pass

    if sys.platform.startswith("win"):
        escaped_text = text.replace("'", "''")
        command = (
            "Add-Type -AssemblyName System.Speech; "
            "$speak = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "$speak.Rate = -2; "
            "$speak.Volume = 100; "
            "try { "
            "  $chineseVoice = $speak.GetInstalledVoices() | "
            "Where-Object { $_.VoiceInfo.Culture.Name -like 'zh-*' } | "
            "Select-Object -First 1; "
            "  if ($chineseVoice) { $speak.SelectVoice($chineseVoice.VoiceInfo.Name); } "
            "} catch { } "
            f"$speak.Speak('{escaped_text}');"
        )
        try:
            completed = subprocess.run(
                ["powershell", "-NoProfile", "-Command", command],
                check=False,
                capture_output=True,
                text=True,
            )
            return completed.returncode == 0
        except FileNotFoundError:
            return False

    for cmd in (
        ["spd-say", "-l", "zh-CN", "-r", "-45", "-p", "5", "-w", text],
        ["espeak", "-v", "cmn", "-s", "90", "-p", "55", text],
    ):
        try:
            completed = subprocess.run(cmd, check=False, capture_output=True, text=True)
            if completed.returncode == 0:
                return True
        except FileNotFoundError:
            continue
    return False


@torch.inference_mode()
def infer_answer(model, tokenizer, frame_bgr: np.ndarray, input_size: int = 448, max_new_tokens: int = 32) -> Optional[int | float]:
    device = next(model.parameters()).device
    dtype = torch.bfloat16 if device.type == "cuda" else torch.float32
    pixel_values = load_frame(frame_bgr, input_size=input_size).to(device=device, dtype=dtype)
    question = (
        "请识别图片中的四则运算算式，只输出算式本身，不要解释。"
        "如果没有算式，只输出 NONE。"
    )
    eos_token_id = tokenizer.eos_token_id
    response = model.chat(
        tokenizer,
        pixel_values,
        question,
        generation_config={
            "max_new_tokens": max_new_tokens,
            "do_sample": False,
            "eos_token_id": eos_token_id,
            "pad_token_id": eos_token_id,
        },
    )
    expr = extract_expression(response)
    if not expr:
        return None
    value = safe_eval(expr)
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return value


def open_usb_camera(camera_index: int, width: int, height: int):
    cap = cv2.VideoCapture(camera_index)
    if not cap.isOpened():
        raise RuntimeError(f"无法打开 USB 摄像头 {camera_index}")

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    return cap


def read_frame(cap) -> Optional[np.ndarray]:
    ok, frame = cap.read()
    if not ok or frame is None:
        return None
    return frame


def wait_and_capture(cap, delay: float, no_preview: bool, camera_name: str) -> Optional[np.ndarray]:
    start = time.monotonic()
    latest_frame = None

    while True:
        elapsed = time.monotonic() - start
        remaining = delay - elapsed
        if remaining <= 0:
            break

        frame = read_frame(cap)
        if frame is not None:
            latest_frame = frame

        if not no_preview and frame is not None:
            display_frame = frame.copy()
            cv2.putText(
                display_frame,
                f"Auto capture in {remaining:.1f}s",
                (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 255, 0),
                2,
            )
            cv2.putText(
                display_frame,
                camera_name,
                (10, 60),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 255, 255),
                2,
            )
            cv2.imshow("camera", display_frame)
            cv2.waitKey(1)

    capture_frame = read_frame(cap)
    if capture_frame is not None:
        return capture_frame
    return latest_frame


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--camera",
        type=int,
        default=0,
        help="USB 摄像头编号，默认 0",
    )
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--delay", type=float, default=10.0, help="启动后等待多少秒再自动抓拍识别")
    parser.add_argument("--input-size", type=int, default=448)
    parser.add_argument("--max-new-tokens", type=int, default=24)
    parser.add_argument("--no-preview", action="store_true")
    parser.add_argument("--speak", action="store_true", default=True, help="识别到答案后通过语音播报")
    parser.set_defaults(speak=True)
    parser.add_argument(
        "--no-ros",
        action="store_true",
        help="不发布 ROS 话题 /field_markers/math_answer",
    )
    args = parser.parse_args()

    model, tokenizer, _, _ = build_model()

    model_input_size = None
    if hasattr(model, "config"):
        model_input_size = getattr(model.config, "force_image_size", None)
        if model_input_size is None and hasattr(model.config, "vision_config"):
            model_input_size = getattr(model.config.vision_config, "image_size", None)

    if isinstance(model_input_size, int) and model_input_size > 0 and args.input_size != model_input_size:
        print(
            f"检测到模型要求输入尺寸为 {model_input_size}，已覆盖 --input-size={args.input_size}",
            flush=True,
        )
        args.input_size = model_input_size

    cap = open_usb_camera(args.camera, args.width, args.height)
    camera_name = f"USB Camera {args.camera}"

    print(f"已打开 {camera_name}", flush=True)
    print(f"{args.delay:.1f} 秒后自动抓拍并识别", flush=True)

    try:
        frame = wait_and_capture(cap, args.delay, args.no_preview, camera_name)
        if frame is None:
            print("未获取到有效图像", flush=True)
            return

        answer = infer_answer(
            model,
            tokenizer,
            frame,
            input_size=args.input_size,
            max_new_tokens=args.max_new_tokens,
        )
        if answer is None:
            print("未检测到有效算式", flush=True)
            return

        print(f"识别到的算式: {answer}", flush=True)
        result = int(answer) % 4
        print(f"计算结果 mod 4: {result}", flush=True)

        if not args.no_ros:
            try:
                from topic_notify import publish_math_answer_once

                publish_math_answer_once(result, raw_expr=answer)
            except Exception as exc:
                print(f"[topic] 发布答案失败: {exc}", flush=True)

        if args.speak:
            spoken = speak_result(result)
            if spoken:
                print("已语音播报答案", flush=True)
            else:
                print("语音播报失败，请检查系统语音环境", flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
