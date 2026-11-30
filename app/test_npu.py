"""
NPU推論サンプル - OpenVINO 2025.x対応
使い方: python npu_inference.py
必要なパッケージ: pip install openvino numpy pillow requests
"""

import numpy as np
from openvino import Core
from openvino import Type
from pathlib import Path
import urllib.request
import sys


def check_npu_availability() -> tuple[bool, str]:
    """NPUデバイスの利用可能性をチェック"""
    core = Core()
    available_devices = core.available_devices
    
    print(f"利用可能なデバイス: {available_devices}")
    
    if "NPU" in available_devices:
        print("NPUハードウェアが検出されました")
        
        # NPUのプロパティを取得
        try:
            device_name = core.get_property("NPU", "FULL_DEVICE_NAME")
            print(f"NPUデバイス名: {device_name}")
        except Exception:
            pass
            
        return True, "NPU"
    else:
        print("NPUが見つかりません。CPUを使用します。")
        return False, "CPU"


def create_simple_cnn_model():
    """
    簡単なCNNモデルを作成（画像分類を想定）
    実際のアプリではHugging FaceやOMZからモデルをダウンロード
    """
    from openvino import opset13 as opset
    from openvino import Model
    
    # 入力: [バッチ, チャンネル, 高さ, 幅] = [1, 3, 224, 224]
    input_shape = [1, 3, 224, 224]
    param = opset.parameter(input_shape, Type.f32, name="input")
    
    # 簡単な畳み込み層
    weights_shape = [16, 3, 3, 3]  # [出力ch, 入力ch, H, W]
    weights = opset.constant(
        np.random.randn(*weights_shape).astype(np.float32) * 0.1,
        Type.f32
    )
    conv = opset.convolution(
        param, weights,
        strides=[1, 1],
        pads_begin=[1, 1],
        pads_end=[1, 1],
        dilations=[1, 1]
    )
    
    # ReLU活性化
    relu = opset.relu(conv)
    
    # グローバル平均プーリング
    axes = opset.constant(np.array([2, 3]), Type.i64)
    gap = opset.reduce_mean(relu, axes, keep_dims=False)
    
    # 全結合層（10クラス分類を想定）
    fc_weights = opset.constant(
        np.random.randn(16, 10).astype(np.float32) * 0.1,
        Type.f32
    )
    logits = opset.matmul(gap, fc_weights, False, False)
    
    # Softmax
    softmax = opset.softmax(logits, axis=-1)
    
    result = opset.result(softmax, name="output")
    
    model = Model([result], [param], "simple_cnn")
    return model


def run_npu_inference():
    """NPUで推論を実行"""
    core = Core()
    
    # Step 1: NPUの利用可能性をチェック
    has_npu, device = check_npu_availability()
    
    # Step 2: モデルを作成
    print("\nモデルを作成中...")
    model = create_simple_cnn_model()
    
    # Step 3: モデルをコンパイル
    print(f"モデルを{device}用にコンパイル中...")
    
    # NPU用の設定
    config = {}
    if device == "NPU":
        config = {
            "PERFORMANCE_HINT": "LATENCY",
        }
    
    compiled_model = core.compile_model(model, device, config)
    
    # Step 4: 入力データを準備（ダミー画像）
    # 実際のアプリでは画像をロードして前処理
    input_data = np.random.randn(1, 3, 224, 224).astype(np.float32)
    print(f"\n入力データの形状: {input_data.shape}")
    
    # Step 5: 推論を実行
    print("推論を実行中...")
    infer_request = compiled_model.create_infer_request()
    infer_request.infer({0: input_data})
    
    # Step 6: 結果を取得
    output = infer_request.get_output_tensor(0).data
    print(f"出力データの形状: {output.shape}")
    print(f"クラス確率: {output[0]}")
    print(f"予測クラス: {np.argmax(output[0])}")
    print(f"最大確率: {np.max(output[0]):.4f}")
    
    return output


def benchmark_inference(device: str, num_iterations: int = 100):
    """推論のベンチマーク"""
    import time
    
    core = Core()
    model = create_simple_cnn_model()
    compiled_model = core.compile_model(model, device)
    
    input_data = np.random.randn(1, 3, 224, 224).astype(np.float32)
    infer_request = compiled_model.create_infer_request()
    
    # ウォームアップ
    for _ in range(10):
        infer_request.infer({0: input_data})
    
    # ベンチマーク
    latencies = []
    for _ in range(num_iterations):
        start = time.perf_counter()
        infer_request.infer({0: input_data})
        end = time.perf_counter()
        latencies.append((end - start) * 1000)
    
    return {
        "device": device,
        "avg_latency_ms": np.mean(latencies),
        "min_latency_ms": np.min(latencies),
        "max_latency_ms": np.max(latencies),
        "std_latency_ms": np.std(latencies),
        "throughput_fps": 1000 / np.mean(latencies)
    }


def main():
    """メイン関数"""
    print("=" * 60)
    print("Intel NPU推論サンプル - OpenVINO")
    print("=" * 60)
    
    try:
        # 基本的な推論
        result = run_npu_inference()
        print("\n推論が正常に完了しました")
        
        # ベンチマーク（オプション）
        print("\n" + "=" * 60)
        print("ベンチマーク")
        print("=" * 60)
        
        core = Core()
        devices_to_test = []
        
        if "NPU" in core.available_devices:
            devices_to_test.append("NPU")
        if "CPU" in core.available_devices:
            devices_to_test.append("CPU")
        
        for device in devices_to_test:
            print(f"\n{device}でベンチマーク中...")
            stats = benchmark_inference(device, num_iterations=50)
            print(f"  平均レイテンシ: {stats['avg_latency_ms']:.2f} ms")
            print(f"  スループット: {stats['throughput_fps']:.1f} FPS")
        
        return 0
        
    except Exception as e:
        print(f"\nエラーが発生しました: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
