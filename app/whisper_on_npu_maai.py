import time
import numpy as np
import queue
import openvino_genai
import sounddevice as sd

import cv2
import os
import copy


# ------------------------------------------------
# ----- 録音設定 -----
SAMPLE_RATE     = 16000        # サンプリングレート
CHANNELS        = 1            # モノラル
CHUNK_DURATION  = 0.1          # チャンク長（秒）
CHUNK_SIZE      = int(SAMPLE_RATE * CHUNK_DURATION)

AUDIO_ACTIVATE_AMPLITUDE_THRESH = 0.02    # 録音開始判定用振幅閾値

BEGIN_SEGMENT_TIME_LIMIT = 0.5    # (区間開始判定)無音とみなす連続時間（秒）
BEGIN_SEGMENT_THRESH     = 0.2    # (区間開始判定)無音とみなす振幅閾値

END_SEGMENT_TIME_LIMIT   = 2.0      # (区間終了判定)無音とみなす連続時間（秒）
END_SEGMENT_THRESH       = 0.1      # (区間終了判定)無音とみなす振幅閾値

AUDIO_GAIN = 1.0 # 録音音声のゲイン調整用

# VAP/VADのモード
# MAAI:MaAIを使用
# MUTETIME:無音区間検出
VAP_MODE = "MUTETIME"  # 使用するVAP/VADのモードを設定（"MAAI" または "MUTETIME"）



recording_device_id = 0

record_dir = "./rec"
send_dir = "./__wavtmp"

# 波形ビジュアライズのための画像設定
img_width  = 640
img_height = 480

# キューと状態変数
audio_queue         = queue.Queue()
audio_queue_maxsize = 10
recording           = False
audio_active        = False
record_frames       = []
#silence_buf_time = 0.0
#active_buf_time  = 0.0

# ------------------------------------------------


# 区間検出の挙動
maai = None
if VAP_MODE == "MAAI":
    from maai import Maai, MaaiOutput, MaaiInput 




# OpenVINO
whisper_pipe = None

def prepare_model( ov_whisper_model_name="whisper-small-ov", ov_device="NPU", verbose=True):
    """
    OpenVINO GenAI Whisperモデルの準備
    """

    if verbose:
        print(f"Preparing OpenVINO GenAI Whisper model: {ov_whisper_model_name} on device: {ov_device}")
        __time_start = time.perf_counter()
    
    # モデルをロード（事前にエクスポートが必要）
    whisper_pipe = openvino_genai.WhisperPipeline( ov_whisper_model_name, device=ov_device)

    if verbose:
        __time_end = time.perf_counter()
        print(f"Model {ov_whisper_model_name} loaded successfully on device: {ov_device}")
        print(f"Time taken to load model: {__time_end - __time_start:.2f} seconds")

    return whisper_pipe


# 画像をshiftピクセル左に移動する関数
# 画像の右端に空白を追加
def shift_x(img, dx, dy):


    # 画像サイズ
    height = img.shape[0]  # 高さ
    width  = img.shape[1]  # 幅

    # 平行移動の変換行列を作成
    affine_matrix = np.float32([[1,0,dx],[0,1,dy]])

    # アファイン変換適用
    affined_img = cv2.warpAffine(img, affine_matrix, (width,height))

    return affined_img

def visualize_amplitude(img=None, amplitude_min=0.0,amplitude_max=1.0, width=640, height=480, audio_active=True, is_recording=False, frames_in_buffer_count=0, rate=1.0):

    stepwise = 2

    if img is None:
        img = np.zeros((height, width, 3), dtype=np.uint8)  # 黒い画像を作成

    # openCVの画像を1ピクセル左に移動する
    img = shift_x(img, -1*stepwise, 0)

    # 画像レベルの0点を中央に設定
    center_y = height // 2

    wave_height_max = center_y - 10  # 波形の最大高さ 

    hakei_color = (160, 160, 160)
    robot_color = (100, 255, 100)
    audio_label = "AUDIO : OFF"
    robot_label = "ROBOT : AVAILABLE"
    
    if audio_active:
        hakei_color = (255, 255, 255)
        audio_label = "AUDIO : ACTIVE"

    if is_recording:
        hakei_color = (100, 255, 100)
        audio_label = "AUDIO : IN SEGMENT"


    # ラベル表示用エリアの下地を黒く塗りつぶし
    cv2.rectangle(img, (0,0), (400,70), (0,0,0), -1)

    # 画面左端に状態表示
    cv2.putText(img, f"{audio_label}:{frames_in_buffer_count:03}", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.5, hakei_color, 1)
    cv2.putText(img, robot_label, (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.5, robot_color, 1)

    cv2.putText(img, f"AUDIO_GAIN:{AUDIO_GAIN:.3f}", (220, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.5, hakei_color, 1)



    # 0点の線を引く
    cv2.line(img, (0, center_y), (width-1, center_y), (255, 255, 255), 1)

    # 録音開始レベルの線を引く
    y_startline_upper = center_y - int(BEGIN_SEGMENT_THRESH * wave_height_max * rate)
    y_startline_lower = center_y + int(BEGIN_SEGMENT_THRESH * wave_height_max * rate)

    cv2.line(img, (0, y_startline_upper), (width-1, y_startline_upper), (50, 50, 200), 1)
    cv2.line(img, (0, y_startline_lower), (width-1, y_startline_lower), (50, 50, 200), 1)

    # 録音終了レベルの線を引く
    y_endline_upper = center_y - int(END_SEGMENT_THRESH * wave_height_max * rate)
    y_endline_lower = center_y + int(END_SEGMENT_THRESH * wave_height_max * rate)
    cv2.line(img, (0, y_endline_upper), (width-1, y_endline_upper), (200, 50, 50), 1)
    cv2.line(img, (0, y_endline_lower), (width-1, y_endline_lower), (200, 50, 50), 1)


    #print(f"Amplitude: {amplitude}")
    # 音声レベルの波形を描画
    # 振幅を正規化して高さを計算
    norm_amplitude_min = int((amplitude_min) * (wave_height_max) * rate)
    norm_amplitude_max = int((amplitude_max) * (wave_height_max) * rate)
    #print(f"norm_amplitude:{norm_amplitude}")
    
    # 振幅の線を描画
    cv2.line(img, (width-1, center_y), (width-1, center_y - norm_amplitude_min), hakei_color, stepwise)
    cv2.line(img, (width-1, center_y), (width-1, center_y - norm_amplitude_max), hakei_color, stepwise)

    return img


def flush_audio_queue():
    global record_frames

    frames_to_process = copy.deepcopy(record_frames)
    wav = np.concatenate(frames_to_process, axis=0)

    samples_seconds = wav.shape[0] / SAMPLE_RATE

    record_frames.clear()

    print(f"Flushing audio queue. Total frames: {len(frames_to_process)}, Total samples: {wav.shape[0]}, Duration: {samples_seconds:.2f} seconds")

    return wav


def prepare_whisper_audio(wav: np.ndarray) -> np.ndarray:
    wav = np.asarray(wav)

    # sounddeviceの mono 入力は (samples, 1) になりがちなので 1次元化
    if wav.ndim == 2:
        if wav.shape[1] == 1:
            wav = wav[:, 0]
        else:
            wav = wav.mean(axis=1)

    wav = wav.astype(np.float32, copy=False)
    wav = np.nan_to_num(wav)

    if wav.size == 0:
        return wav

    peak = float(np.max(np.abs(wav)))
    rms = float(np.sqrt(np.mean(wav ** 2)))

    print(
        f"Audio debug: shape={wav.shape}, dtype={wav.dtype}, "
        f"min={wav.min():.4f}, max={wav.max():.4f}, "
        f"peak={peak:.4f}, rms={rms:.6f}, duration={len(wav) / SAMPLE_RATE:.2f}s"
    )

    # デバッグ段階では [-1, 1] に収める
    if peak > 1.0:
        print("Warning: audio peak exceeds 1.0; clipping to [-1, 1].")
        wav = np.clip(wav, -1.0, 1.0)

    return wav


def transcribe_via_npu(whisper_model, audio_segment, verbose=True):

    if verbose:
        print("Transcribing audio segment via NPU...")
        __time_start = time.perf_counter()

    wav = prepare_whisper_audio(audio_segment)

    # オーディオデータを準備（16kHz、float32）
    audio_data = np.array(wav)  # 実際のオーディオデータ

    # 推論実行
    result = whisper_model.generate(audio_data)
    #print(f"認識結果: {result}")


    if verbose:
        __time_end = time.perf_counter()
        print(f"Transcription completed. Result: {result}")
        print(f"Time taken for transcription: {__time_end - __time_start:.2f} seconds")

    return result

def audio_callback(indata, frames_count, time_info, status):

    # InputStream のコールバック。キューへ生データを流し込むだけ。
    if status:
        print(f"Audio callback status: {status}", flush=True)
    
    audio_queue.put(indata.copy() * AUDIO_GAIN)  # 録音音声のゲイン調整を適用してキューに追加


    while audio_queue_maxsize < audio_queue.qsize():
        try:
            #print("audio_queue is full. Discarding old data...")
            audio_queue.get_nowait()  # キューが満杯の場合、古いデータを破棄
        except queue.Empty:
            break





def transcribe_callback(result):
    print(f"Transcription result:{result}")
    return




def maai_get_result(maai_module):


    turn_takable = False

    # MaAIの結果を待機して取得
    maai_result = maai_module.get_result()
    
    if maai_result is None:
        return False
    # リスト型対応の処理: result の値がリストの場合、最初の要素 [0] を抽出する
    processed_result = {}
    for key, value in maai_result.items():
        if isinstance(value, list) and value:
            # リストの最初の要素を抽出
            processed_result[key] = value[0]
        else:
            # リストではないか、空のリストの場合はそのまま使用
            processed_result[key] = value

    # 頷き/相槌の値を取得 (キーが "nod" や "aizuchi" になっていることを期待)
    nod_val = processed_result.get('nod', processed_result.get('p_nod', -1)) 
    aizuchi_val = processed_result.get('aizuchi', processed_result.get('p_aizuchi', -1)) 
    
    # ターンテイキングの値を取得
    p_now_val = processed_result.get('p_now', -1)
    p_future_val = processed_result.get('p_future', -1)
    
    #output_line = f"Time: {time.time() - start_time:.2f}s | "
    


    # MaAIの結果を描画
    maai_output_canvas = np.zeros((img_height, img_width, 3), dtype=np.uint8)
    maai_output_canvas = cv2.putText(maai_output_canvas, f"Nod: {nod_val:.3f}", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
    maai_output_canvas = cv2.putText(maai_output_canvas, f"Aizuchi: {aizuchi_val:.3f}", (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
    maai_output_canvas = cv2.putText(maai_output_canvas, f"P_Now: {p_now_val:.3f}", (10, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
    maai_output_canvas = cv2.putText(maai_output_canvas, f"P_Future: {p_future_val:.3f}", (10, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
    maai_output_canvas = cv2.putText(maai_output_canvas, f"turn_takable: {turn_takable}", (10, 150), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
    maai_output_canvas = cv2.putText(maai_output_canvas, f"last_turn_held: {last_turn_held}", (10, 180), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

    cv2.imshow("MaAI Output", maai_output_canvas)

    #maai_output_canvas = MaaiOutput.Canvas(width=img_width, height=img_height)
    # 頷き/相槌の予測値が含まれているか確認
    #if nod_val != -1 or aizuchi_val != -1:
    #    pass
    #    # 頷き/相槌の予測がある場合の出力
    #    #output_line += f"Nod: {nod_val:.3f} | Aizuchi: {aizuchi_val:.3f} | P_Now: {p_now_val:.3f}"
    #else:
    #    # 含まれていない場合のデフォルト出力（ターンテイキング予測のみ）
    #    #output_line += f"P_Now: {p_now_val:.3f} | P_Future: {p_future_val:.3f}"

    


    if (0 < p_future_val) and ( 0< p_now_val):
        
        if(last_turn_held == False):
            
            #if (p_now_val < 0.1 ):
            if (p_future_val < 0.5 ):
                turn_takable = True

            #if (p_now_val < p_future_val) and (0.6 < p_future_val):
            #    turn_takable = True


        if (0.4 < p_now_val):
            last_turn_held = False

        '''
        if ( p_now_val < 0.4)and( 0.6 < p_future_val) and (last_turn_held == False):
            
            turn_takable = True
            last_turn_held = True
        
        
        
        elif (0.4 < p_now_val):
            last_turn_held = False
        '''

    return turn_takable



def transcribe_thread(whisper_model, disable_audio_speech_recognition=False, enable_keyinpiut = True, vad_params={}, callback=transcribe_callback):

    global recording, record_frames, silence_buf_time, active_buf_time, AUDIO_GAIN

    if enable_keyinpiut:
        print("Key input enabled.")
    else:
        print("Key input disabled.")
        recording = True


    # 音声認識無効化の場合は、シンプルにテキスト入力を受けるかたちにする
    if disable_audio_speech_recognition:
        while True:
            user_input = input("Enter text > ")
            callback(user_input)
        return




    maai_enabled = False
    if VAP_MODE == "MAAI":
        maai = Maai(
            mode="vap", 
            lang="jp",  # 日本語設定
            frame_rate=10, 
            context_len_sec=3,
            # マイク入力を使用
            audio_ch1=MaaiInput.Mic(), 
            audio_ch2=MaaiInput.Zero(), 
            device="cpu"
        )


        maai.start()
        maai_enabled = True


    if VAP_MODE == "MUTETIME"::





    print("Start recording...  [Ctrl+C] on console->Quit")
    with sd.InputStream( samplerate=SAMPLE_RATE, channels=CHANNELS, blocksize=CHUNK_SIZE, callback=audio_callback):


        visualization_img = None 
        last_turn_held = True

        while True:
            
            turn_takable = False

            try:
                audio_data = audio_queue.get(timeout=1)

                #if recording:
                record_frames.append(audio_data)


                if maai_enabled:
                    maai_result = maai_get_result(maai)



                amplitude_max = np.max(audio_data)
                amplitude_min = np.min(audio_data)
                
                visualization_img = visualize_amplitude(img=visualization_img, 
                                                        amplitude_min=amplitude_min, 
                                                        amplitude_max=amplitude_max, 
                                                        width=img_width, height=img_height, 
                                                        audio_active=audio_active, 
                                                        is_recording=recording, 
                                                        frames_in_buffer_count=len(record_frames), 
                                                        rate=1.0)




                cv2.imshow("Waveform", visualization_img)
                key = cv2.waitKey(10)


                # MAAIの結果を取得して表示する





                if key == ord('9'):
                    AUDIO_GAIN += 1
                if key == ord('8'):
                    AUDIO_GAIN -= 1

                if key == ord('t'):
                    turn_takable = True

                if key == ord('c'):
                    print("Clear recorded segment...")
                    record_frames.clear()

                if key == ord('r'):
                    print("switch recording mode...")
                    recording = not recording

                              
                if key == ord('q'):
                    print("Quit by user.")
                    break


                if turn_takable:
                    print("Transcribe last recorded segment...")
                    wav = flush_audio_queue()
                    trans_result = transcribe_via_npu(whisper_model, wav)
                    callback(trans_result)
                    last_turn_held = True




            except KeyboardInterrupt:
                print("KeyboardInterrupt: Exiting...")
                break



if __name__ == "__main__":


    whisper_pipe = prepare_model(ov_whisper_model_name="./whisper-base-ov", ov_device="NPU")
    # 音声認識スレッドを開始
    transcribe_thread(whisper_pipe,transcribe_callback)

    print("終了")