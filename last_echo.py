
import threading

#from app.fasterwhisper import transcribe_thread
from app.whisper_openvino_npu import prepare_model, transcribe_thread
from server.udpsender import gen_cmd_audio, send_udp_message,find_stackchan_ip
from server.voicevox_tts import synthesize_voice
#from server.stackchan_host import find_stackchan_ip, send_udp_message
import sounddevice as sd
import numpy as np
import winsound
import time


stackchan_mac = "48-27-e2-7a-37-7c"
stackchan_port = 12345

stackchan_ip = find_stackchan_ip(stackchan_mac)

play_on_stackchan = False  # Trueに設定すると、音声をStackchanに送信して再生します。Falseに設定すると、音声をローカルで再生します。


#voicevox_host = "localhost:50021"  # VoiceVoxのホストとポートを指定
voicevox_host = "hydrogen.srmt.nitech.ac.jp:50021"  # VoiceVoxのホストとポートを指定


def playsound_local(audio_file):

    # ローカルで音声を再生する関数
    winsound.PlaySound(audio_file, winsound.SND_FILENAME)




def transcribe_callback(segments, info):

    __time_begin = time.perf_counter()

    for segment in segments:
        print("[%.2fs -> %.2fs] %s" % (segment.start, segment.end, segment.text))
        
        output_wavfilename = f"output.wav"
        output_wavfilepath = f"./server/public_http/{output_wavfilename}"
        
        __time_before_synthesis = time.perf_counter()
        # 音声合成を行う
        synthesize_voice(segment.text, speaker=1, filename=output_wavfilepath, voicevox_host=voicevox_host)

        __time_after_synthesis = time.perf_counter()
        print(f"音声合成にかかった時間: {__time_after_synthesis - __time_before_synthesis:.2f}秒")

        if play_on_stackchan:        
            # UDPで音声データを送信する
            audio_command = gen_cmd_audio(stackchan_ip, "output.wav", port=8080)
            send_udp_message( audio_command, stackchan_ip, stackchan_port)
        else:
            print(f"音声ファイルが {output_wavfilepath} に保存されました。ローカルで再生します。")
            playsound_local(output_wavfilepath)  # ローカルで音声を再生する

        __time_after_playback = time.perf_counter()
        print(f"音声再生にかかった時間: {__time_after_playback - __time_after_synthesis:.2f}秒")

    __time_end = time.perf_counter()
    print(f"音声合成と再生にかかった総時間: {__time_end - __time_begin:.2f}秒")


if __name__ == "__main__":


    whisper_pipe = prepare_model(ov_whisper_model_name="./app/whisper-small-ov", ov_device="NPU")
    # 音声認識スレッドを開始
    transcribe_thread = threading.Thread(target=transcribe_thread, args=(whisper_pipe,transcribe_callback,))
    transcribe_thread.start()


    transcribe_thread.join()

    print("終了")