#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
实时会议同声传译演示程序
支持实时音频捕获和播放功能
"""

import asyncio
import uuid
import os
from pathlib import Path
from dataclasses import dataclass
import logging
from typing import Optional, List
import websockets
from websockets import Headers
import sys
import time
import json
from google.protobuf.json_format import MessageToDict
from websockets.exceptions import InvalidStatusCode
import sounddevice as sd
import soundfile as sf
import numpy as np

# 获取当前脚本所在目录
current_dir = os.path.dirname(os.path.abspath(__file__))

# 计算 python_protogen 目录的路径
protogen_dir = os.path.join(current_dir, "python_protogen")

# 只添加一次 python_protogen 目录
sys.path.append(protogen_dir)

# 现在可以直接导入所有模块
from products.understanding.ast.ast_service_pb2 import TranslateRequest, ReqParams, TranslateResponse
from common.events_pb2 import Type

# Configuration
@dataclass
class Config:
    ws_url: str
    app_key: str
    access_key: str
    resource_id: str
    # Add other config fields as needed


@dataclass
class Audio:
    format: str = None
    rate: int = None
    bits: Optional[int] = None
    channel: Optional[int] = None
    binary_data: Optional[bytes] = None


@dataclass
class TranslateRequestData:
    session_id: str
    event: str
    source_audio: Optional[Audio] = None
    target_audio: Optional[Audio] = None
    mode: Optional[str] = None
    source_language: Optional[str] = None
    target_language: Optional[str] = None


@dataclass
class TranslateResponseData:
    event: str
    session_id: str
    sequence: int
    text: str
    data: bytes
    spk_chg: bool
    message: str = None


# Audio Configuration
AUDIO_FORMAT = 'wav'
SAMPLE_RATE = 16000
CHANNELS = 1
BITS_PER_SAMPLE = 16
CHUNK_SIZE = 3200  # 100ms audio at 16kHz


class AudioCapture:
    """音频捕获类，使用 sounddevice 从虚拟音频设备实时录制音频"""
    
    def __init__(self, sample_rate: int = SAMPLE_RATE, channels: int = CHANNELS):
        self.sample_rate = sample_rate
        self.channels = channels
        self.audio_buffer = bytearray()
        self.is_recording = False
        self.capture_task = None
        # 查找CABLE Output虚拟音频设备
        self.device_id = self._find_cable_output_device()
        # 噪音过滤相关参数
        self.energy_history = []  # 能量历史记录
        self.energy_threshold = None  # 动态能量阈值
        self.min_energy_threshold = 50.0  # 最小阈值（避免完全静音环境）
        self.energy_window_size = 50  # 能量统计窗口大小
    
    def calculate_energy(self, audio_data: np.ndarray) -> float:
        """计算音频片段的RMS能量值"""
        if len(audio_data) == 0:
            return 0.0
        return np.sqrt(np.mean(audio_data.astype(np.float64) ** 2))
    
    def update_energy_threshold(self):
        """动态更新能量阈值（基于历史能量的相对值）"""
        if len(self.energy_history) < 10:
            return
        
        # 使用最近能量的平均值作为参考
        recent_energies = self.energy_history[-self.energy_window_size:]
        avg_energy = np.mean(recent_energies)
        
        # 阈值为平均能量的30%（可调整）
        self.energy_threshold = max(avg_energy * 0.3, self.min_energy_threshold)
        
    def is_speech(self, audio_data: np.ndarray) -> bool:
        """判断是否为人声（而非背景噪音）"""
        energy = self.calculate_energy(audio_data)
        
        # 记录能量历史
        self.energy_history.append(energy)
        if len(self.energy_history) > self.energy_window_size * 2:
            self.energy_history = self.energy_history[-self.energy_window_size * 2:]
        
        # 更新动态阈值
        self.update_energy_threshold()
        
        # 如果阈值还未建立，默认认为是语音
        if self.energy_threshold is None:
            return True
        
        return energy > self.energy_threshold
    
    def _find_cable_output_device(self):
        """查找CABLE Output虚拟音频设备"""
        devices = sd.query_devices()
        for i, device in enumerate(devices):
            if 'CABLE Output' in device['name'] and device['max_input_channels'] > 0:
                logging.info(f"找到CABLE Output设备: 索引{i}, {device['name']}")
                return i
        logging.warning("未找到CABLE Output设备，将使用默认输入设备")
        return None
        
    async def start_capture(self):
        """开始音频捕获"""
        self.is_recording = True
        self.capture_task = asyncio.create_task(self._capture_audio())
        logging.info("音频捕获已启动")
        
    async def stop_capture(self):
        """停止音频捕获"""
        self.is_recording = False
        if self.capture_task:
            await self.capture_task
            self.capture_task = None
        logging.info("音频捕获已停止")
        
    async def _capture_audio(self):
        """音频捕获协程"""
        device_params = {'samplerate': self.sample_rate, 'channels': self.channels, 
                        'dtype': 'int16', 'blocksize': CHUNK_SIZE}
        if self.device_id is not None:
            device_params['device'] = self.device_id
            
        stream = sd.InputStream(**device_params)
        with stream:
            while self.is_recording:
                data, overflowed = stream.read(CHUNK_SIZE)
                if overflowed:
                    logging.warning("音频缓冲区溢出")
                # Convert to bytes
                audio_bytes = data.tobytes()
                self.audio_buffer.extend(audio_bytes)
                await asyncio.sleep(0.05)  # 减少延迟到50ms
            
    def get_audio_chunk(self, max_size: int) -> bytes:
        """获取音频数据块"""
        chunk = bytes(self.audio_buffer[:max_size])
        del self.audio_buffer[:max_size]
        return chunk
            
    def has_data(self) -> bool:
        """检查是否有音频数据"""
        return len(self.audio_buffer) > 0


class AudioPlayer:
    """音频播放类，使用 sounddevice 实时流式播放翻译后的音频"""
    
    def __init__(self, sample_rate: int = 24000, channels: int = 1, out_dir: str = "output"):
        self.sample_rate = sample_rate
        self.channels = channels
        self.out_dir = out_dir
        self.audio_counter = 0
        self.playback_stream = None
        self.is_playing = False
        self.playback_queue = []  # 播放队列
        self.buffer_lock = __import__('threading').Lock()  # 线程锁
        self.total_samples_received = 0
        self.total_samples_played = 0
        os.makedirs(self.out_dir, exist_ok=True)
        
        # 使用系统默认输出设备（扬声器），不使用CABLE设备
        # 这样翻译音频只有自己能听到，不会传到Lark会议
        self.device_id = None
        
        # 启动流式播放
        self._start_streaming_playback()
    
    def _start_streaming_playback(self):
        """启动流式播放"""
        try:
            # 创建设备参数
            device_params = {
                'samplerate': self.sample_rate,
                'channels': self.channels,
                'dtype': np.int16,
                'callback': self._playback_callback,
                'blocksize': 1920,  # 80ms @ 24kHz
                'latency': 'low'
            }
            
            # 使用系统默认输出设备（扬声器）
            # 这样翻译音频只通过扬声器播放，只有自己能听到
            if self.device_id is not None:
                device_params['device'] = self.device_id
                logging.info(f"将音频输出到指定设备 (ID={self.device_id})")
            else:
                logging.info("使用系统默认输出设备（扬声器）- 翻译音频仅自己可听到")
            
            # 创建输出流
            self.playback_stream = sd.OutputStream(**device_params)
            self.playback_stream.start()
            self.is_playing = True
            logging.info(f"流式播放已启动 (采样率={self.sample_rate}Hz)")
        except Exception as e:
            logging.error(f"启动流式播放失败: {e}")
    
    def _playback_callback(self, outdata, frames, time, status):
        """播放回调函数 - 从队列中获取数据"""
        if status:
            logging.debug(f"播放状态: {status}")
        
        # 需要填充的样本数
        samples_needed = frames * self.channels
        
        with self.buffer_lock:
            # 从队列中获取数据
            output_data = np.zeros(samples_needed, dtype=np.int16)
            current_pos = 0
            
            while len(self.playback_queue) > 0 and current_pos < samples_needed:
                chunk = self.playback_queue[0]
                available = min(len(chunk), samples_needed - current_pos)
                
                output_data[current_pos:current_pos + available] = chunk[:available]
                current_pos += available
                
                if available >= len(chunk):
                    # 使用完整个chunk
                    self.playback_queue.pop(0)
                else:
                    # 只取了一部分
                    self.playback_queue[0] = chunk[available:]
            
            self.total_samples_played += current_pos
        
        # 填充输出缓冲区
        outdata.flat = output_data
    
    def add_audio_data(self, pcm_data: np.ndarray):
        """添加音频数据到播放队列"""
        with self.buffer_lock:
            self.playback_queue.append(pcm_data)
            self.total_samples_received += len(pcm_data)
        
    async def play_audio(self, audio_data: bytes):
        """播放音频数据（PCM格式）- 流式播放"""
        try:
            # 将PCM数据转换为numpy数组
            buffer_data = bytes(audio_data)
            
            # 检查是否为float32格式
            if len(buffer_data) % 4 == 0:
                pcm_float = np.frombuffer(buffer_data, dtype=np.float32)
                # 转换为int16
                if abs(np.min(pcm_float)) <= 1.0 and abs(np.max(pcm_float)) <= 1.0:
                    pcm_data = (pcm_float * 32767).astype(np.int16)
                else:
                    pcm_data = np.frombuffer(buffer_data, dtype=np.int16)
            else:
                pcm_data = np.frombuffer(buffer_data, dtype=np.int16)
            
            # 添加到播放队列（流式播放）
            self.add_audio_data(pcm_data)
            
            duration = len(pcm_data) / self.sample_rate
            logging.debug(f"音频数据已添加播放队列 ({duration:.3f}秒)")
            
        except Exception as e:
            logging.error(f"音频播放错误: {e}")
            import traceback
            logging.error(traceback.format_exc())
    
    def stop(self):
        """停止播放"""
        if self.playback_stream:
            self.playback_stream.stop()
            self.playback_stream.close()
            logging.info("流式播放已停止")


async def send_request(ws, request: TranslateRequestData):
    """Send request to WebSocket server"""
    request_data = TranslateRequest()
    request_data.request_meta.SessionID = request.session_id
    if request.event == "Type_StartSession":
        request_data.event = Type.StartSession
    elif request.event == "Type_TaskRequest":
        request_data.event = Type.TaskRequest
    elif request.event == "Type_FinishSession":
        request_data.event = Type.FinishSession
    request_data.user.uid = "ast_py_client"
    request_data.user.did = "ast_py_client"
    request_data.source_audio.format = "wav"
    request_data.source_audio.rate = 16000
    request_data.source_audio.bits = 16
    request_data.source_audio.channel = 1
    if request.source_audio.binary_data:
        request_data.source_audio.binary_data = request.source_audio.binary_data
    request_data.target_audio.format = "pcm"  # 改为PCM格式，更容易处理
    request_data.target_audio.rate = 24000
    request_data.target_audio.bits = 16  # 添加位深配置
    request_data.target_audio.channel = 1  # 添加声道配置
    request_data.request.mode = "s2s"
    # 设置源语言为英文，目标语言为中文（会议场景：英文→中文，中文保持原样）
    request_data.request.source_language = "en"  # 源语言为英文
    request_data.request.target_language = "zh"  # 目标语言为中文
    await ws.send(request_data.SerializeToString())


async def receive_message(ws) -> TranslateResponseData:
    """Receive and parse response from server"""
    response = await ws.recv()
    Response_data = TranslateResponse()
    Response_data.ParseFromString(response)

    response_text = Response_data.text 
    if Response_data.event == Type.UsageResponse:
        response_dict = MessageToDict(Response_data)
        response_text = json.dumps(response_dict, indent=2, ensure_ascii=False)

    return TranslateResponseData(
        event=Response_data.event,
        session_id=Response_data.response_meta.SessionID,
        sequence=Response_data.response_meta.Sequence,
        text=response_text,
        data=Response_data.data,
        spk_chg=Response_data.spk_chg,
        message=Response_data.response_meta.Message
    )


async def build_http_headers(conf: Config, conn_id: str) -> Headers:
    """Build WebSocket connection headers from config"""
    headers = Headers({
        "X-Api-App-Key": conf.app_key,
        "X-Api-Access-Key": conf.access_key,
        "X-Api-Resource-Id": conf.resource_id,
        "X-Api-Connect-Id": conn_id
    })
    return headers


async def process_translation(conf: Config, audio_capture: AudioCapture, audio_player: AudioPlayer, out_dir: str = "output"):
    """处理实时翻译的主函数"""
    # 确保输出目录存在
    os.makedirs(out_dir, exist_ok=True)
    logging.info(f"输出目录已创建: {out_dir}")
    
    # Connect to server
    conn = None
    try:
        conn_id = str(uuid.uuid4())
        headers = await build_http_headers(conf, conn_id)
        
        # 兼容不同版本的websockets
        try:
            # 新版本 websockets >= 10.0
            conn = await websockets.connect(
                conf.ws_url,
                extra_headers=headers,
                max_size=1000000000,
                ping_interval=None
            )
        except TypeError:
            # 旧版本 websockets < 10.0
            conn = await websockets.connect(
                conf.ws_url,
                additional_headers=headers,
                max_size=1000000000,
                ping_interval=None
            )
        
        # 获取响应头，websockets 16.0版本需要使用其他方法
        log_id = "unknown"
        logging.info(f"Connected to server (logg id={log_id})")
        
        # Start session
        session_id = str(uuid.uuid4())
        start_request = TranslateRequestData(
            session_id=session_id,
            event="Type_StartSession",
            source_audio=Audio(format="wav", rate=16000, bits=16, channel=1),
            target_audio=Audio(format="pcm", rate=24000, bits=16, channel=1),  # 改为pcm
            mode="s2s",
            source_language="en",  # 源语言为英文
            target_language="zh"  # 目标语言为中文
        )
        
        await send_request(conn, start_request)
        resp = await receive_message(conn)
        
        if resp.event != Type.SessionStarted:
            logging.error(f"Unexpected response logid: {log_id}")
            logging.error(f"Unexpected response: {resp.event}")
            logging.error(f"Unexpected response message: {resp.message}")
            return
            
        logging.info(f"Session (ID={session_id}) started.")
        
        # 启动音频捕获
        await audio_capture.start_capture()
        
        # 创建发送和接收任务
        sender_task = asyncio.create_task(send_audio_chunks(conn, session_id, audio_capture))
        receiver_task = asyncio.create_task(receive_and_process_responses(conn, session_id, audio_player, out_dir))
        
        # 等待键盘输入停止
        await asyncio.create_task(wait_for_stop())
        
        # 停止任务
        await audio_capture.stop_capture()
        await send_finish_session(conn, session_id)
        
        # 等待任务完成
        sender_task.cancel()
        receiver_task.cancel()
        
    except Exception as e:
        logging.error(f"Translation process error: {e}")
    finally:
        if conn:
            await conn.close()


async def send_audio_chunks(ws, session_id: str, audio_capture: AudioCapture):
    """发送音频数据块（持续发送，避免服务器超时）"""
    try:
        chunk_count = 0
        while True:
            if audio_capture.has_data():
                # 尝试获取更多音频数据，确保发送频率足够
                while audio_capture.has_data():
                    audio_chunk = audio_capture.get_audio_chunk(CHUNK_SIZE)
                    chunk_count += 1
                    
                    # 将音频数据转换为numpy数组进行能量检测
                    audio_np = np.frombuffer(audio_chunk, dtype=np.int16)
                    energy = audio_capture.calculate_energy(audio_np)
                    
                    # 记录能量用于动态阈值计算
                    audio_capture.energy_history.append(energy)
                    if len(audio_capture.energy_history) > audio_capture.energy_window_size * 2:
                        audio_capture.energy_history = audio_capture.energy_history[-audio_capture.energy_window_size * 2:]
                    audio_capture.update_energy_threshold()
                    
                    # 始终发送音频数据给服务器（避免超时）
                    chunk_request = TranslateRequestData(
                        session_id=session_id,
                        event="Type_TaskRequest",
                        source_audio=Audio(binary_data=audio_chunk)
                    )
                    
                    await send_request(ws, chunk_request)
                    
                    # 每10个chunk输出一次日志
                    if chunk_count % 10 == 0:
                        threshold_str = f"{audio_capture.energy_threshold:.2f}" if audio_capture.energy_threshold is not None else "N/A"
                        logging.info(f"已发送 {chunk_count} 个音频块 (最新能量: {energy:.2f}, 阈值: {threshold_str})")
                    
            await asyncio.sleep(0.05)  # 减少延迟到50ms
            
    except Exception as e:
        logging.error(f"发送音频块错误: {e}")
        import traceback
        logging.error(traceback.format_exc())
        raise


async def send_finish_session(ws, session_id: str):
    """发送结束会话请求"""
    finish_request = TranslateRequestData(
        session_id=session_id,
        event="Type_FinishSession",
        source_audio=Audio()
    )
    await send_request(ws, finish_request)
    logging.info("FinishSession request is sent.")


async def receive_and_process_responses(ws, session_id: str, audio_player: AudioPlayer, out_dir: str):
    """接收并处理翻译响应（支持完整句子识别）"""
    recv_audio = bytearray()
    recv_text = []
    current_sentence_text = []  # 当前句子的文本
    last_text_time = time.time()
    sentence_gap_threshold = 0.5  # 500ms无新文本认为句子结束
    
    try:
        while True:
            resp = await receive_message(ws)
            
            logging.info(
                f"Receive message (event={resp.event}, session_id={resp.session_id}): "
                f"seq: {resp.sequence}, text:{resp.text}, audio data length:{len(resp.data)}, spk_chg: {resp.spk_chg}"
            )
            
            if resp.event == Type.SessionFailed or resp.event == Type.SessionCanceled:
                logging.error(f"Session failed, message: {resp.message}")
                raise Exception("Session faild")
                
            if resp.event == Type.SessionFinished:
                # 输出最后一个句子
                if current_sentence_text:
                    full_sentence = ' '.join(current_sentence_text)
                    logging.info(f"[完整句子] {full_sentence}")
                break
                
            if resp.event != Type.UsageResponse:
                if resp.data:
                    # 只播放音频，不保存到文件
                    await audio_player.play_audio(resp.data)
                    recv_audio.extend(resp.data)
                
                if resp.text:
                    current_time = time.time()
                    
                    # 检查是否超过句子间隔阈值
                    if current_sentence_text and (current_time - last_text_time) > sentence_gap_threshold:
                        # 输出完整句子
                        full_sentence = ' '.join(current_sentence_text)
                        logging.info(f"[完整句子] {full_sentence}")
                        current_sentence_text = []
                    
                    # 添加到当前句子
                    current_sentence_text.append(resp.text)
                    last_text_time = current_time
                    
    except Exception as e:
        logging.error(f"Receive message error: {e}")
    finally:
        # 输出最后一个句子
        if current_sentence_text:
            full_sentence = ' '.join(current_sentence_text)
            logging.info(f"[完整句子] {full_sentence}")
        
        # Save final audio file
        if recv_audio:
            os.makedirs(out_dir, exist_ok=True)
            timestamp = int(time.time())
            output_path = Path(out_dir) / f"translate_audio_{timestamp}.wav"
            try:
                # 将PCM数据保存为WAV文件
                buffer_data = bytes(recv_audio)
                
                # 检查是否为float32格式
                if len(buffer_data) % 4 == 0:
                    pcm_float = np.frombuffer(buffer_data, dtype=np.float32)
                    # 转换为int16
                    if abs(np.min(pcm_float)) <= 1.0 and abs(np.max(pcm_float)) <= 1.0:
                        pcm_data = (pcm_float * 32767).astype(np.int16)
                    else:
                        pcm_data = np.frombuffer(buffer_data, dtype=np.int16)
                else:
                    pcm_data = np.frombuffer(buffer_data, dtype=np.int16)
                
                sf.write(str(output_path), pcm_data, 24000, format='WAV', subtype='PCM_16')
                
                logging.info(f"Session finished, audio is saved as: {output_path}")
                if recv_text:
                    logging.info(f"Session finished, text is: {' '.join(recv_text)}")
            except Exception as e:
                logging.error(f"Save audio file: {e}")
        else:
            logging.error("Session finished, no audio data is received.")


# 全局停止标志，供GUI使用
_stop_flag = False

def set_stop_flag():
    """设置停止标志（供GUI调用）"""
    global _stop_flag
    _stop_flag = True

def reset_stop_flag():
    """重置停止标志"""
    global _stop_flag
    _stop_flag = False

async def wait_for_stop():
    """等待用户输入停止命令或GUI停止信号"""
    global _stop_flag
    logging.info("按 'q' 然后回车停止翻译...")
    stop_event = asyncio.Event()
    
    def keyboard_listener():
        """键盘监听器线程"""
        while True:
            key = input()
            if key.lower() == 'q':
                stop_event.set()
                break
                
    # 创建线程监听键盘输入
    import threading
    listener_thread = threading.Thread(target=keyboard_listener, daemon=True)
    listener_thread.start()
    
    # 同时检查GUI停止标志和键盘事件
    while not _stop_flag:
        if stop_event.is_set():
            break
        await asyncio.sleep(0.1)
    
    _stop_flag = False  # 重置标志
    logging.info("停止指令已接收，正在结束会话...")


# Example usage
async def main():
    conf = Config(ws_url="wss://openspeech.bytedance.com/api/v4/ast/v2/translate",
                   app_key="xxxxxxxxxxxxxxxxxxxxxxxxxxx",
                   access_key="xxxxxxxxxxxxxxxxxxxxxxxxxxx",
                  resource_id="volc.service_type.10053")
                  
    start = time.time()
    
    # 创建音频捕获和播放实例
    audio_capture = AudioCapture()
    out_dir = "output2"
    audio_player = AudioPlayer(out_dir=out_dir)
    
    # 运行翻译过程
    await process_translation(conf, audio_capture, audio_player, out_dir=out_dir)
    
    end = time.time()
    logging.info(f"Total time: {end - start:.6f} 秒")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logging.info("程序已被用户中断")
    except Exception as e:
        logging.error(f"程序错误: {e}")
