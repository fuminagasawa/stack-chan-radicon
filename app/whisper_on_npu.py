"""
Whisperによる音声認識 - NPU対応
使い方: python whisper_npu_transcribe.py
必要なパッケージ: pip install openvino-genai numpy
"""

import numpy as np
from pathlib import Path
import time


def transcribe_with_whisper_simulation():
    """
    Whisper音声認識のシミュレーション
    実際のアプリではOpenVINO GenAIを使用
    """
    print("Whisper音声認識デモ（NPU対応）")
    print("-" * 50)
    
    # OpenVINOデバイス確認
    from openvino.runtime import Core
    core = Core()
    
    device = "NPU" if "NPU" in core.available_devices else "CPU"
    print(f"使用デバイス: {device}")
    
    # ダミーオーディオデータ（16kHz、5秒）
    sample_rate = 16000
    duration_sec = 5
    audio_samples = np.random.randn(sample_rate * duration_sec).astype(np.float32)
    
    print(f"\nオーディオデータ:")
    print(f"  サンプルレート: {sample_rate} Hz")
    print(f"  長さ: {duration_sec} 秒")
    print(f"  サンプル数: {len(audio_samples)}")
    
    # 実際のWhisper推論例（OpenVINO GenAI使用時）
    print("\n実際のWhisper推論には以下のコマンドを使用:")
    print("  # モデルのエクスポート")
    print("  optimum-cli export openvino --model openai/whisper-tiny whisper-tiny-ov")
    print("  # INT8量子化（オプション）")
    print("  optimum-cli export openvino --model openai/whisper-base whisper-base-int8 --weight-format int8")


def whisper_genai_example():
    """
    OpenVINO GenAIを使ったWhisper推論の例
    """
    code_example = '''
# OpenVINO GenAI Whisper推論サンプル
# 必要: pip install openvino-genai

import openvino_genai as ov_genai
import numpy as np

# モデルをロード（事前にエクスポートが必要）
pipe = ov_genai.WhisperPipeline("whisper-tiny-ov", device="NPU")

# オーディオデータを準備（16kHz、float32）
audio_data = np.array(...)  # 実際のオーディオデータ

# 推論実行
result = pipe.generate(audio_data)
print(f"認識結果: {result}")
'''
    print("\n=== OpenVINO GenAI Whisperコード例 ===")
    print(code_example)


def main():
    """音声認識デモ"""
    transcribe_with_whisper_simulation()
    whisper_genai_example()


if __name__ == "__main__":
    main()
