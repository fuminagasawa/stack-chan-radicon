

import requests
import json
import sys

from udpsender import gen_cmd_audio, send_udp_message, gen_cmd_stream,find_stackchan_ip


# 音声合成を行う関数
def synthesize_voice(text, speaker=1, filename="output.wav",voicevox_host="localhost:50021"):


    # 1. テキストから音声合成のためのクエリを作成
    query_payload = {'text': text, 'speaker': speaker}
    
    query_response = requests.post(f'http://{voicevox_host}/audio_query', params=query_payload)

    if query_response.status_code != 200:
        print(f"Error in audio_query: {query_response.text}")
        return

    query = query_response.json()
    print(f"Audio query created: {json.dumps(query, ensure_ascii=False)}")

    # 2. クエリを元に音声データを生成
    synthesis_payload = {'speaker': speaker}
    synthesis_response = requests.post(f'http://{voicevox_host}/synthesis', params=synthesis_payload, json=query)


    if synthesis_response.status_code == 200:
        # 音声ファイルとして保存
        with open(filename, 'wb') as f:
            f.write(synthesis_response.content)
        print(f"音声が {filename} に保存されました。")
    else:
        print(f"Error in synthesis: {synthesis_response.text}")


if __name__ == "__main__":
    
    
    stackchan_ip = "192.168.137.161"
    #stackchan_ip = find_stackchan_ip()
    stackchan_port = 12345
    host_port = 8080

    #voicevox_host = "localhost:50021"
    voicevox_host = "hydrogen.srmt.nitech.ac.jp:50021"

    # 読み上げたいテキスト
    text = "ほげほげふがふが"


    #text = "吾輩は猫である。名前はまだ無い。どこで生れたかとんと見当がつかぬ。なんでも薄暗いじめじめした所でニャーニャー泣いていた事だけは記憶している。"

    if 2 < len(sys.argv):
        text = sys.argv[1]

    output_wavfilename = f"voicevox_output.wav"

    # 音声合成の実行
    synthesize_voice(text, speaker=3, filename=f"./public_http/{output_wavfilename}", voicevox_host=voicevox_host)

    # UDPでスタックちゃんに再生コマンドを送信
    #message = gen_cmd_audio(stackchan_ip, output_wavfilename, port=host_port)
    message = gen_cmd_stream(stackchan_ip, output_wavfilename)
    send_udp_message(message, stackchan_ip, stackchan_port)

    #send_udp_file_stream(f"./public_http/{output_wavfilename}", stackchan_ip, stackchan_port)




    



