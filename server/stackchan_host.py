


# ｽﾀｯｸﾁｬﾝからのリクエストに応答するためのHTTPサーバ
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse,HTMLResponse,FileResponse
from starlette.middleware.cors import CORSMiddleware 

from pydantic import BaseModel
from typing import List, Union

import asyncio
import uvicorn
import json
import uuid
import time
import os
import socket
import struct
import threading
import wave

app = FastAPI()
port_to_listen = 8080

public_http_path = "./public_http" 


# CORS対策
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,   # 追記により追加
    allow_methods=["*"],      # 追記により追加
    allow_headers=["*"]       # 追記により追加
)



def get_file_from_path(path):

    path = f"{public_http_path}/{path}"

    return FileResponse(path)


# ---------------------------------------------
# UDPストリーミング送信
#  パケット形式: [seq: uint32 little endian][PCMデータ]
#  終端:         b"[EOS]"
#  WAVヘッダはサーバ側で取り除き、PCMのみを送る（フォーマットはHTTPレスポンスで通知）
STREAM_PAYLOAD_BYTES  = 1024   # 1パケットあたりのPCMバイト数（偶数にすること）
STREAM_PREBUFFER_PKTS = 6      # 最初に間隔を詰めて送るパケット数（M5側のプリバッファ分）
STREAM_START_DELAY_S  = 0.05   # HTTPレスポンスがM5に届くのを待つ時間


def read_wav_info(file_path):
    with wave.open(file_path, 'rb') as w:
        return {
            "sample_rate": w.getframerate(),
            "bits":        w.getsampwidth() * 8,
            "channels":    w.getnchannels(),
            "frames":      w.getnframes(),
        }


def send_udp_file_stream(target_host, target_port, file_path):

    with wave.open(file_path, 'rb') as w:
        sample_rate = w.getframerate()
        bytes_per_frame = w.getsampwidth() * w.getnchannels()
        pcm = w.readframes(w.getnframes())

    frames_per_pkt = STREAM_PAYLOAD_BYTES // bytes_per_frame
    pkt_bytes = frames_per_pkt * bytes_per_frame
    pkt_duration = frames_per_pkt / sample_rate   # 1パケットの再生時間[s]

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        time.sleep(STREAM_START_DELAY_S)

        n_pkts = (len(pcm) + pkt_bytes - 1) // pkt_bytes
        print(f"Streaming {file_path}: {len(pcm)} bytes, {n_pkts} packets, {sample_rate}Hz -> {target_host}:{target_port}")

        t0 = time.perf_counter()
        for seq in range(n_pkts):
            chunk = pcm[seq * pkt_bytes:(seq + 1) * pkt_bytes]
            sock.sendto(struct.pack('<I', seq) + chunk, (target_host, target_port))

            # 実時間ペースで送る（最初のSTREAM_PREBUFFER_PKTS個は詰めて送る）
            if seq < STREAM_PREBUFFER_PKTS:
                time.sleep(0.005)
                t0 = time.perf_counter()
            else:
                target = t0 + (seq - STREAM_PREBUFFER_PKTS + 1) * pkt_duration
                wait = target - time.perf_counter()
                if wait > 0:
                    time.sleep(wait)

        # 終端通知（UDPは落ちることがあるので複数回送る）
        for _ in range(3):
            sock.sendto(b'[EOS]', (target_host, target_port))
            time.sleep(0.01)
        print("Streaming finished")
    finally:
        sock.close()







# HTTPで静的ファイルを読み、返す
def get_file( request:Request):

    path = request.url.path[1:]  # 先頭のスラッシュを削除してパスを取得
    if path == "":
        path = "index.html"  # デフォルトのファイル名を指定

    path = f"{public_http_path}/{path}"

    allowed_extensions = [".html", ".css", ".js"]
    if not any(path.endswith(ext) for ext in allowed_extensions):
        return HTMLResponse(content="Filetype not found", status_code=404)


    print("get file:{}".format(path))

    try:
        return get_file_from_path(path) #FileResponse(path)
        #return HTMLResponse(content=content, status_code=200)
    except FileNotFoundError:
        return HTMLResponse(content="File not found", status_code=404)
    



@app.get("/")
async def get_root(request: Request):
    return get_file(request)


# {file_path:path} がワイルドカードとして機能
@app.get("/files/{file_path:path}")
async def read_file(file_path: str):

    return get_file_from_path(file_path)


@app.post("/stream_audio/{file_path:path}")
async def get_audio_stream(request: Request, file_path:str):

    file_path = f"{public_http_path}/{file_path}"

    if not os.path.isfile(file_path):
        return JSONResponse(content={"error": "File not found"}, status_code=404)

    # 受信ポートはクエリ or JSONボディから取得
    return_port = request.query_params.get("recv_port")
    if return_port is None:
        try:
            body = await request.json()
            return_port = body.get("recv_port")
        except Exception:
            pass
    return_port = int(return_port or 4423)

    try:
        info = read_wav_info(file_path)
    except wave.Error as e:
        return JSONResponse(content={"error": f"Unsupported WAV: {e}"}, status_code=400)

    # 送信は別スレッドで行い、HTTPレスポンスはすぐに返す
    # （ここで送信完了まで待つと、M5側がPOSTの応答待ちで固まり受信ループに入れない）
    threading.Thread(
        target=send_udp_file_stream,
        kwargs=dict(file_path=file_path, target_host=request.client.host, target_port=return_port),
        daemon=True,
    ).start()

    return JSONResponse(content={"message": "Audio stream started", **info}, status_code=200)





if __name__ == "__main__":


    # このスクリプトの存在するパスを取得
    import os
    here_path = os.path.abspath(__file__)
    print(f"here_path:{here_path}")



    # root_pathはこのスクリプトが動作しているパスに合わせて変更する
    uvicorn.run(app, host="0.0.0.0", port=port_to_listen, log_level="info")
