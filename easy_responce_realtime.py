
import threading

#from app.fasterwhisper import transcribe_thread
from app.whisper_on_npu_maai import prepare_model, transcribe_thread
from server.udpsender import gen_cmd_audio, send_udp_message,find_stackchan_ip
from server.voicevox_tts import synthesize_voice
#from server.stackchan_host import find_stackchan_ip, send_udp_message
import sounddevice as sd
import numpy as np
import winsound
import time
import os, json, re, threading, time
from openai import OpenAI
import cv2


stackchan_mac = "48-27-e2-7a-37-7c"
stackchan_port = 12345
print(f"Stackchan MAC Address: {stackchan_mac}")
stackchan_ip = find_stackchan_ip(stackchan_mac)
print(f"Stackchan IP Address: {stackchan_ip}")



# 動作フラグ ---------------------------------------------------
enable_TTS        = False               # Trueに設定すると、音声合成を有効にします。
play_on_stackchan = False               # Trueに設定すると、音声をStackchanに送信して再生します。Falseに設定すると、音声をローカルで再生します。
enable_audio_speech_recognition = True # 音声認識をやるかどうかを設定するフラグ

#voicevox_host = "localhost:50021"  # VoiceVoxのホストとポートを指定
voicevox_host = "hydrogen.srmt.nitech.ac.jp:50021"  # VoiceVoxのホストとポートを指定


__shutdown_flag = False

# データ保持 ---------------------------------------------------

timeline_context = {}  # 会話のコンテキストなどを保持する辞書
current_recieved_utterances = []  # 現在受信したユーザーの発話を保持する変数


chatlog = []  # 会話の履歴を保持するリスト。こちらはターンごとの履歴。

flag_current_turn_takable = False # 今この瞬間、ターンテイキングが可能かどうかを示すフラグ



# -------------------------------------------------------------



# ローカルで音声を再生する関数
def playsound_local(audio_file):
    winsound.PlaySound(audio_file, winsound.SND_FILENAME)


api_key = os.getenv("OPENAI_API_KEY")
print(f"OPENAI_API_KEY: {api_key[:8]}......{api_key[-4:]}")
client = OpenAI(api_key=api_key) 

llm_model_name     = "gpt-5.4-mini"

def generate_by_llm( model_use, prompt):

    response = client.responses.create(model=model_use, input=prompt)
    return response.output_text


# 雑にLLMで応答を生成する関数
def generate_response(input_text):

    chatlog.append({"role": "user", "content": input_text})  # ユーザーの発言を会話履歴に追加


    prompt_base = f'''
    あなたはフレンドリーな小型おしゃべりロボットです。以下の会話の履歴とユーザーの発言に対して、簡潔で丁寧な応答を日本語で生成してください。発言はタメ口で、一言二言程度の発言としてください。\n\n入力: {input_text}\n\n応答:
    '''

    prompt = prompt_base + "\n".join([f"{entry['role']}: {entry['content']}" for entry in chatlog])


    response_text = generate_by_llm( llm_model_name, prompt)


    chatlog.append({"role": "robot", "content": response_text})  # LLMの応答を会話履歴に追加

    return response_text

# システム応答の出力
def output_response(response_text, verbose=0):


    if enable_TTS:
        __time_before_synthesis = time.perf_counter()
        # 音声合成を行う
        synthesize_voice( responce_text, speaker=1, filename=output_wavfilepath, voicevox_host=voicevox_host)

        __time_after_synthesis = time.perf_counter()
        if verbose:
            print(f"音声合成にかかった時間: {__time_after_synthesis - __time_before_synthesis:.2f}秒")

        if play_on_stackchan:        
            # UDPで音声データを送信する
            audio_command = gen_cmd_audio(stackchan_ip, "output.wav", port=8080)
            send_udp_message( audio_command, stackchan_ip, stackchan_port)
        else:
            if verbose:
                print(f"音声ファイルが {output_wavfilepath} に保存されました。ローカルで再生します。")
            playsound_local(output_wavfilepath)  # ローカルで音声を再生する

        __time_after_playback = time.perf_counter()
        if verbose:
            print(f"音声再生にかかった時間: {__time_after_playback - __time_after_synthesis:.2f}秒")

        __time_end = time.perf_counter()
        if verbose:
            print(f"音声合成と再生にかかった総時間: {__time_end - __time_begin:.2f}秒")
    else:
        print(f"SYSTEM > {responce_text}")
        #print("音声合成が無効化されています。")


# 音声認識結果を処理するコールバック関数
def transcribe_callback(result):

    __time_begin = time.perf_counter()


    #segments = [result]

    print("[segment] %s" % (result))
    # TTS用の音声ファイル    
    output_wavfilename = f"output.wav"
    output_wavfilepath = f"./server/public_http/{output_wavfilename}"


    current_recieved_utterances.append(result)  # 現在受信したユーザーの発話を追加




    # 応答生成
    #responce_text = generate_response(result)
    #print(f"生成された応答: {responce_text}")


    #output_response(responce_text)



def turntake_and_response():

    # ターンテイクと応答生成の処理を行う関数
    if current_recieved_utterances:

        latest_utterance = ""
        for uttr in current_recieved_utterances:
            latest_utterance += f"{uttr}\n" 


        chatlog.append({"role": "user", "content": latest_utterance})  # 最新のユーザー発話を会話履歴に追加

        responce_text = generate_response(latest_utterance)
        print(f"生成された応答: {responce_text}")
        chatlog.append({"role": "robot", "content": responce_text})  # 生成された応答を会話履歴に追加
        
        output_response(responce_text)


        current_recieved_utterances.clear()  # 応答生成後に現在の発話をクリア

    


#
def draw_main_ui():


    global flag_current_turn_takable, current_recieved_utterances, chatlog

    canvas = np.zeros((480, 640, 3), dtype=np.uint8)


    if flag_current_turn_takable:
        cv2.putText(canvas, "Turn Taking: ON", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
    else:
        cv2.putText(canvas, "Turn Taking: OFF", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)


    cv2.imshow("Stack-chan Radicon",canvas)
    
    return cv2.waitKey(1)



# メインスレッド
def process_main_thread():
    global flag_current_turn_takable


    while True:
        
        time.sleep(1)  # メインスレッドを待機状態にする

        
        if flag_current_turn_takable:
            #turntake_and_response()
            flag_current_turn_takable = False



        key = draw_main_ui()

        if key == 27:  # ESCキーで終了
            break

        if key == ord('t'): 
            flag_current_turn_takable = True


        


    cv2.destroyAllWindows()
    exit()





if __name__ == "__main__":


    whisper_pipe = prepare_model(ov_whisper_model_name="./app/whisper-base-ov", ov_device="NPU")
    # 音声認識スレッドを開始
    transcribe_thread = threading.Thread(target=transcribe_thread, args=(whisper_pipe,(not enable_audio_speech_recognition) ,transcribe_callback,))
    transcribe_thread.start()


    transcribe_thread.join()

    print("終了")