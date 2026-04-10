#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
反向同声传译演示程序
功能：捕获麦克风语音（中文）→ 翻译成英文 → 输出到CABLE Input让Lark会议听到
注意：需要在Lark中将麦克风输入设置为 CABLE Output
"""

import asyncio
import uuid
import os
from pathlib import Path
from dataclasses import dataclass
import logging
from typing import Optional
import websockets
from websockets import Headers
import sys
import time
import json
from google.protobuf.json_format import MessageToDict
import sounddevice as sd
import soundfile as sf
import numpy as np

# 获取当前脚本所在目录
current_dir = os.path.dirname(os.path.abspath(__file__))

# 计算 python_protogen 目录的路径
protogen_dir = os.path.join(current_dir, "python_protogen")

# 添加 python_protogen 目录到路径
sys.path.append(protogen_dir)

# 导入所有模块
from products.understanding.ast.ast_service_pb2 import TranslateRequest, TranslateResponse
from common.events_pb2 import Type

# Configuration
@dataclass
class Config:
    ws_url: str
    app_key: str
    access_key: str
    resource_id: str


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


class MicrophoneCapture:
    """麦克风音频捕获类"""
    
    def __init__(self, sample_rate: int = SAMPLE_RATE, channels: int = CHANNELS):
        self.sample_rate = sample_rate
        self.channels = channels
        self.audio_buffer = bytearray()
        self.is_recording = False
        self.capture_task = None
        
        # 查找麦克风设备
        self.device_id = self._find_microphone_device()
        
        # 噪音过滤相关参数
        self.energy_history = []
        self.energy_threshold = None
        self.min_energy_threshold = 50.0
        self.energy_window_size = 50
    
    def _find_microphone_device(self):
        """查找物理麦克风设备（排除CABLE等虚拟设备，避免音频环回）"""
        devices = sd.query_devices()
        logging.info("可用音频输入设备:")
        for i, device in enumerate(devices):
            if device['max_input_channels'] > 0:
                logging.info(f"  [{i}] {device['name']}")
        
        # 查找物理麦克风（排除虚拟音频设备，避免捕获CABLE Output形成环回）
        for i, device in enumerate(devices):
            if device['max_input_channels'] > 0:
                device_name = device['name'].lower()
                # 排除虚拟音频设备
                if 'cable' not in device_name and 'virtual' not in device_name:
                    # 优先选择包含mic或realtek的设备
                    if 'mic' in device_name or 'realtek' in device_name:
                        logging.info(f"\n选择麦克风设备: 索引{i}, {device['name']}")
                        return i
        
        # 如果没找到特定设备，使用默认输入设备
        default_device = sd.default.device[0]
        logging.warning(f"\n未找到特定麦克风设备，使用默认输入设备: 索引{default_device}")
        return default_device
    
    def calculate_energy(self, audio_data: np.ndarray) -> float:
        """计算音频片段的RMS能量值"""
        if len(audio_data) == 0:
            return 0.0
        return np.sqrt(np.mean(audio_data.astype(np.float64) ** 2))
    
    def update_energy_threshold(self):
        """动态更新能量阈值"""
        if len(self.energy_history) < 10:
            return
        
        recent_energies = self.energy_history[-self.energy_window_size:]
        avg_energy = np.mean(recent_energies)
        self.energy_threshold = max(avg_energy * 0.3, self.min_energy_threshold)
    
    async def start_capture(self):
        """开始音频捕获"""
        self.is_recording = True
        self.capture_task = asyncio.create_task(self._capture_audio())
        logging.info("麦克风音频捕获已启动")
        
    async def stop_capture(self):
        """停止音频捕获"""
        self.is_recording = False
        if self.capture_task:
            await self.capture_task
            self.capture_task = None
        logging.info("麦克风音频捕获已停止")
        
    async def _capture_audio(self):
        """音频捕获协程 - 持续捕获所有音频"""
        device_params = {
            'samplerate': self.sample_rate, 
            'channels': self.channels, 
            'dtype': 'int16', 
            'blocksize': CHUNK_SIZE
        }
        if self.device_id is not None:
            device_params['device'] = self.device_id
            
        stream = sd.InputStream(**device_params)
        with stream:
            while self.is_recording:
                data, overflowed = stream.read(CHUNK_SIZE)
                if overflowed:
                    logging.warning("音频缓冲区溢出")
                
                # 持续添加所有音频数据（包括静音）
                audio_bytes = data.tobytes()
                self.audio_buffer.extend(audio_bytes)
                
                # 计算能量用于日志显示
                audio_np = np.frombuffer(data, dtype=np.int16)
                energy = self.calculate_energy(audio_np)
                
                # 记录能量历史
                self.energy_history.append(energy)
                if len(self.energy_history) > self.energy_window_size * 2:
                    self.energy_history = self.energy_history[-self.energy_window_size * 2:]
                self.update_energy_threshold()
                
                await asyncio.sleep(0.05)
            
    def get_audio_chunk(self, max_size: int) -> bytes:
        """获取音频数据块"""
        chunk = bytes(self.audio_buffer[:max_size])
        del self.audio_buffer[:max_size]
        return chunk
            
    def has_data(self) -> bool:
        """检查是否有音频数据"""
        return len(self.audio_buffer) > 0


class CableOutputPlayer:
    """音频播放类，将翻译后的音频输出到CABLE Input和扬声器（用于测试）"""
    
    def __init__(self, sample_rate: int = 24000, channels: int = 1):
        self.sample_rate = sample_rate
        self.channels = channels
        self.playback_stream = None
        self.speaker_stream = None  # 扬声器播放流
        self.is_playing = False
        self.playback_queue = []
        self.speaker_queue = []  # 扬声器播放队列
        self.buffer_lock = __import__('threading').Lock()
        
        # 查找CABLE Input设备
        self.device_id = self._find_cable_input_device()
        
        # 启动流式播放
        self._start_streaming_playback()
        # self._start_speaker_playback()  # 暂时禁用扬声器播放，避免音频环回
    
    def _find_cable_input_device(self):
        """查找CABLE Input虚拟音频设备"""
        devices = sd.query_devices()
        logging.info("可用音频输出设备:")
        for i, device in enumerate(devices):
            if device['max_output_channels'] > 0:
                logging.info(f"  [{i}] {device['name']}")
        
        # 首先查找CABLE Input
        for i, device in enumerate(devices):
            if 'CABLE Input' in device['name'] and device['max_output_channels'] > 0:
                logging.info(f"\n找到CABLE Input设备: 索引{i}, {device['name']}")
                return i
        
        # 如果没找到CABLE Input，尝试查找VB-Audio Point的Output设备
        for i, device in enumerate(devices):
            if 'VB-Audio Point' in device['name'] and 'Output' in device['name'] and device['max_output_channels'] > 0:
                logging.info(f"\n找到VB-Audio Point Output设备: 索引{i}, {device['name']}")
                return i
        
        # 如果还是没找到，尝试查找Output (VB-Audio Point)
        for i, device in enumerate(devices):
            device_name = device['name']
            if 'Output' in device_name and 'VB-Audio Point' in device_name and device['max_output_channels'] > 0:
                logging.info(f"\n找到Output (VB-Audio Point)设备: 索引{i}, {device_name}")
                return i
        
        logging.warning("\n未找到CABLE Input或VB-Audio Point设备，将使用默认输出设备")
        return None
    
    def _start_streaming_playback(self):
        """启动流式播放"""
        try:
            device_params = {
                'samplerate': self.sample_rate,
                'channels': self.channels,
                'dtype': np.int16,
                'callback': self._playback_callback,
                'blocksize': 1920,  # 80ms @ 24kHz
                'latency': 'low'
            }
            
            if self.device_id is not None:
                device_params['device'] = self.device_id
                logging.info(f"将翻译音频输出到CABLE Input (ID={self.device_id})")
                logging.info("⚠️  请确保在Lark会议中将麦克风设置为: CABLE Output")
            else:
                logging.warning("未找到CABLE Input设备，使用默认输出设备")
            
            self.playback_stream = sd.OutputStream(**device_params)
            self.playback_stream.start()
            self.is_playing = True
            logging.info(f"流式播放已启动 (采样率={self.sample_rate}Hz)")
        except Exception as e:
            logging.error(f"启动流式播放失败: {e}")
    
    def _start_speaker_playback(self):
        """启动扬声器播放（用于测试，让用户能听到翻译后的英文）"""
        try:
            device_params = {
                'samplerate': self.sample_rate,
                'channels': self.channels,
                'dtype': np.int16,
                'callback': self._speaker_callback,
                'blocksize': 1920,  # 80ms @ 24kHz
                'latency': 'low'
            }
            
            # 使用默认输出设备（扬声器/耳机）
            self.speaker_stream = sd.OutputStream(**device_params)
            self.speaker_stream.start()
            logging.info("扬声器播放已启动（你可以听到翻译后的英文）")
        except Exception as e:
            logging.error(f"启动扬声器播放失败: {e}")
    
    def _speaker_callback(self, outdata, frames, time, status):
        """扬声器播放回调函数"""
        if status:
            logging.debug(f"扬声器播放状态: {status}")
        
        samples_needed = frames * self.channels
        
        with self.buffer_lock:
            output_data = np.zeros(samples_needed, dtype=np.int16)
            current_pos = 0
            
            while len(self.speaker_queue) > 0 and current_pos < samples_needed:
                chunk = self.speaker_queue[0]
                available = min(len(chunk), samples_needed - current_pos)
                
                output_data[current_pos:current_pos + available] = chunk[:available]
                current_pos += available
                
                if available >= len(chunk):
                    self.speaker_queue.pop(0)
                else:
                    self.speaker_queue[0] = chunk[available:]
        
        outdata.flat = output_data
    
    def _playback_callback(self, outdata, frames, time, status):
        """CABLE播放回调函数"""
        if status:
            logging.debug(f"播放状态: {status}")
        
        samples_needed = frames * self.channels
        
        with self.buffer_lock:
            output_data = np.zeros(samples_needed, dtype=np.int16)
            current_pos = 0
            
            while len(self.playback_queue) > 0 and current_pos < samples_needed:
                chunk = self.playback_queue[0]
                available = min(len(chunk), samples_needed - current_pos)
                
                output_data[current_pos:current_pos + available] = chunk[:available]
                current_pos += available
                
                if available >= len(chunk):
                    self.playback_queue.pop(0)
                else:
                    self.playback_queue[0] = chunk[available:]
        
        outdata.flat = output_data
    
    def add_audio_data(self, pcm_data: np.ndarray):
        """添加音频数据到播放队列"""
        with self.buffer_lock:
            self.playback_queue.append(pcm_data)
            # 扬声器输出已禁用，避免音频环回
            # self.speaker_queue.append(pcm_data.copy())
    
    async def play_audio(self, audio_data: bytes):
        """播放音频数据（PCM格式）"""
        try:
            buffer_data = bytes(audio_data)
            
            # 检查是否为float32格式
            if len(buffer_data) % 4 == 0:
                pcm_float = np.frombuffer(buffer_data, dtype=np.float32)
                if abs(np.min(pcm_float)) <= 1.0 and abs(np.max(pcm_float)) <= 1.0:
                    pcm_data = (pcm_float * 32767).astype(np.int16)
                else:
                    pcm_data = np.frombuffer(buffer_data, dtype=np.int16)
            else:
                pcm_data = np.frombuffer(buffer_data, dtype=np.int16)
            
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
            logging.info("CABLE流式播放已停止")
        
        if self.speaker_stream:
            self.speaker_stream.stop()
            self.speaker_stream.close()
            logging.info("扬声器播放已停止")


# WebSocket通信函数
async def send_request(ws, request: TranslateRequestData):
    """发送请求到WebSocket服务器"""
    request_data = TranslateRequest()
    request_data.request_meta.SessionID = request.session_id
    
    if request.event == "Type_StartSession":
        request_data.event = Type.StartSession
    elif request.event == "Type_TaskRequest":
        request_data.event = Type.TaskRequest
    elif request.event == "Type_FinishSession":
        request_data.event = Type.FinishSession
    
    request_data.user.uid = "ast_reverse_client"
    request_data.user.did = "ast_reverse_client"
    
    request_data.source_audio.format = "wav"
    request_data.source_audio.rate = 16000
    request_data.source_audio.bits = 16
    request_data.source_audio.channel = 1
    
    if request.source_audio.binary_data:
        request_data.source_audio.binary_data = request.source_audio.binary_data
    
    request_data.target_audio.format = "pcm"
    request_data.target_audio.rate = 24000
    request_data.target_audio.bits = 16
    request_data.target_audio.channel = 1
    
    request_data.request.mode = "s2s"
    # 中文→英文
    request_data.request.source_language = "zh"
    request_data.request.target_language = "en"
    
    await ws.send(request_data.SerializeToString())


async def receive_message(ws) -> TranslateResponseData:
    """接收并解析服务器响应"""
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
    """构建WebSocket连接头"""
    headers = Headers({
        "X-Api-App-Key": conf.app_key,
        "X-Api-Access-Key": conf.access_key,
        "X-Api-Resource-Id": conf.resource_id,
        "X-Api-Connect-Id": conn_id
    })
    return headers


async def process_reverse_translation(conf: Config, audio_capture: MicrophoneCapture, audio_player: CableOutputPlayer, out_dir: str = "output_reverse"):
    """处理反向翻译的主函数（中文→英文）"""
    os.makedirs(out_dir, exist_ok=True)
    logging.info(f"输出目录已创建: {out_dir}")
    logging.info("=" * 60)
    logging.info("反向同声传译模式：中文 → 英文")
    logging.info("请对着麦克风说中文，翻译后的英文将输出到Lark会议")
    logging.info("⚠️  请确保在Lark会议中将麦克风设置为: CABLE Output")
    logging.info("=" * 60)
    
    conn = None
    try:
        conn_id = str(uuid.uuid4())
        headers = await build_http_headers(conf, conn_id)
        
        # 连接WebSocket服务器
        try:
            conn = await websockets.connect(
                conf.ws_url,
                extra_headers=headers,
                max_size=1000000000,
                ping_interval=None
            )
        except TypeError:
            conn = await websockets.connect(
                conf.ws_url,
                additional_headers=headers,
                max_size=1000000000,
                ping_interval=None
            )
        
        log_id = "unknown"
        logging.info(f"已连接到服务器 (log_id={log_id})")
        
        # 启动会话
        session_id = str(uuid.uuid4())
        start_request = TranslateRequestData(
            session_id=session_id,
            event="Type_StartSession",
            source_audio=Audio(format="wav", rate=16000, bits=16, channel=1),
            target_audio=Audio(format="pcm", rate=24000, bits=16, channel=1),
            mode="s2s",
            source_language="zh",  # 源语言：中文
            target_language="en"   # 目标语言：英文
        )
        
        await send_request(conn, start_request)
        resp = await receive_message(conn)
        
        if resp.event != Type.SessionStarted:
            logging.error(f"会话启动失败: {resp.event}")
            logging.error(f"错误信息: {resp.message}")
            return
            
        logging.info(f"会话已启动 (ID={session_id})")
        
        # 启动音频捕获
        await audio_capture.start_capture()
        
        # 创建发送和接收任务
        sender_task = asyncio.create_task(send_audio_chunks(conn, session_id, audio_capture))
        receiver_task = asyncio.create_task(receive_responses(conn, session_id, audio_player, out_dir))
        
        # 等待用户停止
        await asyncio.create_task(wait_for_stop())
        
        # 停止任务
        await audio_capture.stop_capture()
        await send_finish_session(conn, session_id)
        
        sender_task.cancel()
        receiver_task.cancel()
        
    except Exception as e:
        logging.error(f"翻译过程错误: {e}")
        import traceback
        logging.error(traceback.format_exc())
    finally:
        if conn:
            await conn.close()


async def send_audio_chunks(ws, session_id: str, audio_capture: MicrophoneCapture):
    """发送音频数据块"""
    try:
        chunk_count = 0
        while True:
            if audio_capture.has_data():
                while audio_capture.has_data():
                    audio_chunk = audio_capture.get_audio_chunk(CHUNK_SIZE)
                    chunk_count += 1
                    
                    # 能量检测
                    audio_np = np.frombuffer(audio_chunk, dtype=np.int16)
                    energy = audio_capture.calculate_energy(audio_np)
                    
                    audio_capture.energy_history.append(energy)
                    if len(audio_capture.energy_history) > audio_capture.energy_window_size * 2:
                        audio_capture.energy_history = audio_capture.energy_history[-audio_capture.energy_window_size * 2:]
                    audio_capture.update_energy_threshold()
                    
                    # 发送音频数据
                    chunk_request = TranslateRequestData(
                        session_id=session_id,
                        event="Type_TaskRequest",
                        source_audio=Audio(binary_data=audio_chunk)
                    )
                    
                    await send_request(ws, chunk_request)
                    
                    if chunk_count % 10 == 0:
                        threshold_str = f"{audio_capture.energy_threshold:.2f}" if audio_capture.energy_threshold is not None else "N/A"
                        logging.info(f"已发送 {chunk_count} 个音频块 (能量: {energy:.2f}, 阈值: {threshold_str})")
                    
            await asyncio.sleep(0.05)
            
    except Exception as e:
        logging.error(f"发送音频块错误: {e}")
        raise


async def send_finish_session(ws, session_id: str):
    """发送结束会话请求"""
    finish_request = TranslateRequestData(
        session_id=session_id,
        event="Type_FinishSession",
        source_audio=Audio()
    )
    await send_request(ws, finish_request)
    logging.info("已发送结束会话请求")


async def receive_responses(ws, session_id: str, audio_player: CableOutputPlayer, out_dir: str):
    """接收并处理翻译响应"""
    recv_audio = bytearray()
    recv_text = []
    current_sentence_text = []
    last_text_time = time.time()
    sentence_gap_threshold = 0.5
    
    try:
        while True:
            resp = await receive_message(ws)
            
            logging.info(
                f"[英文翻译] event={resp.event}, seq={resp.sequence}, "
                f"text={resp.text}, audio_len={len(resp.data)}"
            )
            
            if resp.event == Type.SessionFailed or resp.event == Type.SessionCanceled:
                logging.error(f"会话失败: {resp.message}")
                raise Exception("Session failed")
                
            if resp.event == Type.SessionFinished:
                if current_sentence_text:
                    full_sentence = ' '.join(current_sentence_text)
                    logging.info(f"[完整英文句子] {full_sentence}")
                break
                
            if resp.event != Type.UsageResponse:
                if resp.data:
                    # 播放翻译后的英文音频到CABLE Input
                    await audio_player.play_audio(resp.data)
                    recv_audio.extend(resp.data)
                
                if resp.text:
                    current_time = time.time()
                    
                    if current_sentence_text and (current_time - last_text_time) > sentence_gap_threshold:
                        full_sentence = ' '.join(current_sentence_text)
                        logging.info(f"[完整英文句子] {full_sentence}")
                        current_sentence_text = []
                    
                    current_sentence_text.append(resp.text)
                    last_text_time = current_time
                    
    except Exception as e:
        logging.error(f"接收响应错误: {e}")
    finally:
        if current_sentence_text:
            full_sentence = ' '.join(current_sentence_text)
            logging.info(f"[完整英文句子] {full_sentence}")
        
        # 保存音频文件
        if recv_audio:
            os.makedirs(out_dir, exist_ok=True)
            timestamp = int(time.time())
            output_path = Path(out_dir) / f"reverse_translate_{timestamp}.wav"
            try:
                buffer_data = bytes(recv_audio)
                if len(buffer_data) % 4 == 0:
                    pcm_float = np.frombuffer(buffer_data, dtype=np.float32)
                    if abs(np.min(pcm_float)) <= 1.0 and abs(np.max(pcm_float)) <= 1.0:
                        pcm_data = (pcm_float * 32767).astype(np.int16)
                    else:
                        pcm_data = np.frombuffer(buffer_data, dtype=np.int16)
                else:
                    pcm_data = np.frombuffer(buffer_data, dtype=np.int16)
                
                sf.write(str(output_path), pcm_data, 24000, format='WAV', subtype='PCM_16')
                logging.info(f"翻译音频已保存: {output_path}")
            except Exception as e:
                logging.error(f"保存音频文件失败: {e}")
        else:
            logging.warning("会话结束，未收到音频数据")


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
        while True:
            key = input()
            if key.lower() == 'q':
                stop_event.set()
                break
    
    import threading
    listener_thread = threading.Thread(target=keyboard_listener, daemon=True)
    listener_thread.start()
    
    # 同时检查GUI停止标志和键盘事件
    while not _stop_flag:
        if stop_event.is_set():
            break
        await asyncio.sleep(0.1)
    
    _stop_flag = False  # 重置标志
    logging.info("收到停止指令，正在结束会话...")


# 主函数
async def main():
    conf = Config(
        ws_url="wss://openspeech.bytedance.com/api/v4/ast/v2/translate",
        app_key="xxxxxxxxxxxxxxxxxxxxxxxx",
        access_key="xxxxxxxxxxxxxxxxxxxxxxxxxxxx",
        resource_id="volc.service_type.10053"
    )
    
    start = time.time()
    
    # 创建麦克风捕获和CABLE输出实例
    audio_capture = MicrophoneCapture()
    audio_player = CableOutputPlayer()
    
    # 运行反向翻译
    await process_reverse_translation(conf, audio_capture, audio_player)
    
    end = time.time()
    logging.info(f"总耗时: {end - start:.6f} 秒")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logging.info("程序已被用户中断")
    except Exception as e:
        logging.error(f"程序错误: {e}")
        import traceback
        logging.error(traceback.format_exc())
