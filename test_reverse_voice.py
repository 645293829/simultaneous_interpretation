#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试类：从麦克风捕获语音并播放到CABLE Input设备
用于测试 ast_reverse_demo.py 的音频捕获和翻译功能
"""

import time
import pyttsx3
import sounddevice as sd
import numpy as np
import wave
import os
import threading
import asyncio


class LarkSimulator:
    """
    Lark会议模拟器：
    1. 从麦克风捕获语音（你说中文）
    2. 实时播放到CABLE Input设备（让ast_reverse_demo.py捕获并翻译）
    3. 用于验证中文→英文翻译是否正确
    """
    
    def __init__(self, sample_rate=16000, channels=1):
        """
        初始化Lark模拟器
        
        Args:
            sample_rate: 采样率（默认16000Hz，与ast_reverse_demo.py输入一致）
            channels: 声道数（默认单声道）
        """
        self.sample_rate = sample_rate
        self.channels = channels
        
        # 查找物理麦克风设备（输入）
        self.input_device_id = self._find_input_device()
        
        # 查找CABLE Input设备（输出）
        self.output_device_id = self._find_output_device()
        
        if self.output_device_id is None:
            raise Exception("未找到CABLE Input或VB-Audio Point设备")
        
        print(f"使用音频输入设备: {sd.query_devices(self.input_device_id)['name']}")
        print(f"使用音频输出设备: {sd.query_devices(self.output_device_id)['name']}")
        
        # 录音状态
        self.is_recording = False
        self.audio_buffer = []
        
        # 初始化文本转语音引擎（用于生成固定测试音频）
        self.engine = self._init_tts_engine()
    
    def _find_input_device(self):
        """查找物理麦克风设备（用于捕获你的语音）"""
        devices = sd.query_devices()
        print("\n可用音频输入设备:")
        for i, device in enumerate(devices):
            if device['max_input_channels'] > 0:
                print(f"  [{i}] {device['name']}")
        
        # 查找物理麦克风（排除CABLE/Virtual设备）
        for i, device in enumerate(devices):
            if device['max_input_channels'] > 0:
                device_name = device['name'].lower()
                # 排除虚拟音频设备
                if 'cable' not in device_name and 'virtual' not in device_name:
                    # 优先选择包含mic或realtek的设备
                    if 'mic' in device_name or 'realtek' in device_name:
                        print(f"\n找到麦克风设备: 索引{i}, {device['name']}")
                        return i
        
        # 如果没找到特定设备，使用默认输入设备
        default_device = sd.default.device[0]
        print(f"\n未找到特定麦克风设备，使用默认输入设备: 索引{default_device}")
        return default_device
    
    def _find_output_device(self):
        """查找CABLE Input设备（用于播放测试音频）"""
        devices = sd.query_devices()
        print("\n可用音频输出设备:")
        for i, device in enumerate(devices):
            if device['max_output_channels'] > 0:
                print(f"  [{i}] {device['name']}")
        
        # 查找CABLE Input设备
        for i, device in enumerate(devices):
            if 'CABLE Input' in device['name'] and device['max_output_channels'] > 0:
                print(f"\n找到CABLE Input设备: 索引{i}, {device['name']}")
                return i
        
        # 如果没找到CABLE Input，尝试查找VB-Audio Point的Output设备
        for i, device in enumerate(devices):
            if 'VB-Audio Point' in device['name'] and 'Output' in device['name'] and device['max_output_channels'] > 0:
                print(f"\n找到VB-Audio Point Output设备: 索引{i}, {device['name']}")
                return i
        
        print("\n未找到CABLE Input设备，将使用默认输出设备")
        return sd.default.device[1]
    
    def _init_tts_engine(self):
        """初始化文本转语音引擎"""
        engine = pyttsx3.init()
        
        # 设置语音属性
        voices = engine.getProperty('voices')
        engine.setProperty('rate', 150)  # 语速
        engine.setProperty('volume', 1.0)  # 音量
        
        # 选择中文语音
        selected_voice = False
        for voice in voices:
            if 'chinese' in voice.languages or 'zh' in voice.languages or '中文' in voice.name:
                engine.setProperty('voice', voice.id)
                print(f"使用语音: {voice.name} ({voice.languages})")
                selected_voice = True
                break
        
        # 如果没有找到中文语音，使用默认语音
        if not selected_voice:
            print("警告: 未找到中文语音，使用默认语音")
        
        return engine
    
    def generate_test_audio(self, text, output_file="test_reverse_audio.wav"):
        """
        生成英文测试音频文件
        
        Args:
            text: 要转换的英文文本
            output_file: 输出的WAV文件路径
            
        Returns:
            生成的WAV文件路径
        """
        print(f"\n生成测试音频: {text}")
        
        # 确保输出目录存在
        output_dir = os.path.dirname(output_file)
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)
        
        # 使用pyttsx3将文本转换为WAV
        self.engine.save_to_file(text, output_file)
        self.engine.runAndWait()
        
        # 检查文件是否生成成功
        if os.path.exists(output_file):
            print(f"测试音频已生成: {output_file}")
            return output_file
        else:
            raise Exception(f"无法生成测试音频文件: {output_file}")
    
    def play_audio_to_device(self, wav_file):
        """
        播放WAV文件到CABLE Input设备
        
        Args:
            wav_file: WAV文件路径
        """
        print(f"\n开始播放中文音频到CABLE Input...")
        
        try:
            # 读取WAV文件
            with wave.open(wav_file, 'rb') as wf:
                num_channels = wf.getnchannels()
                sample_width = wf.getsampwidth()
                framerate = wf.getframerate()
                nframes = wf.getnframes()
                
                print(f"音频文件信息:")
                print(f"  声道数: {num_channels}")
                print(f"  采样位深: {sample_width * 8}bit")
                print(f"  采样率: {framerate}Hz")
                print(f"  帧数: {nframes}")
                
                # 读取音频数据
                audio_data = wf.readframes(nframes)
                audio_array = np.frombuffer(audio_data, dtype=np.int16)
                
                # 如果采样率不匹配，进行重采样
                if framerate != self.sample_rate:
                    print(f"  重采样: {framerate}Hz -> {self.sample_rate}Hz")
                    from scipy import signal
                    audio_array = signal.resample(audio_array, int(len(audio_array) * self.sample_rate / framerate))
                    audio_array = audio_array.astype(np.int16)
                
                # 如果是多声道，转换为单声道
                if num_channels > 1:
                    audio_array = audio_array.reshape(-1, num_channels).mean(axis=1).astype(np.int16)
                
                # 播放音频到CABLE Input设备
                sd.play(audio_array, samplerate=self.sample_rate, device=self.output_device_id)
                
                # 等待播放完成
                duration = len(audio_array) / self.sample_rate
                print(f"  播放时长: {duration:.2f}秒")
                print(f"  ⚠️  ast_reverse_demo.py 应该从CABLE Output捕获这段音频")
                time.sleep(duration + 0.5)
                
                print("音频播放完成")
                
        except Exception as e:
            print(f"播放错误: {e}")
            import traceback
            print(traceback.format_exc())
    
    def start_microphone_test(self, duration=10):
        """
        开始麦克风测试：从麦克风捕获语音并实时播放到CABLE Input
        
        Args:
            duration: 录音时长（秒），默认10秒
        """
        print(f"\n{'='*60}")
        print("麦克风实时测试模式")
        print(f"{'='*60}")
        print(f"将从你的麦克风捕获语音，并实时输出到CABLE Input")
        print(f"ast_reverse_demo.py 会捕获并翻译成英文")
        print(f"\n请对着麦克风说话...（{duration}秒后自动停止）")
        print(f"按 Ctrl+C 可提前停止")
        print(f"{'='*60}\n")
        
        self.is_recording = True
        self.audio_buffer = []
        
        # 创建输入流（麦克风）
        def input_callback(indata, frames, time_info, status):
            if status:
                print(f"输入状态: {status}")
            # 将捕获的音频添加到缓冲区
            self.audio_buffer.append(indata.copy())
        
        # 创建输出流（CABLE Input）
        def output_callback(outdata, frames, time_info, status):
            if status:
                print(f"输出状态: {status}")
            
            # 从缓冲区获取音频数据播放
            if len(self.audio_buffer) > 0:
                # 获取最早的音频块
                audio_chunk = self.audio_buffer.pop(0)
                # 确保数据长度匹配
                if len(audio_chunk) >= frames:
                    outdata[:] = audio_chunk[:frames]
                else:
                    # 数据不足，补零
                    outdata[:len(audio_chunk)] = audio_chunk
                    outdata[len(audio_chunk):] = 0
            else:
                # 缓冲区为空，输出静音
                outdata.fill(0)
        
        try:
            # 打开输入流（麦克风）
            input_stream = sd.InputStream(
                device=self.input_device_id,
                channels=self.channels,
                samplerate=self.sample_rate,
                dtype=np.int16,
                blocksize=1024,
                callback=input_callback
            )
            
            # 打开输出流（CABLE Input）
            output_stream = sd.OutputStream(
                device=self.output_device_id,
                channels=self.channels,
                samplerate=self.sample_rate,
                dtype=np.int16,
                blocksize=1024,
                callback=output_callback
            )
            
            # 启动流
            input_stream.start()
            output_stream.start()
            
            print("✓ 音频路由已启动")
            print(f"  输入: {sd.query_devices(self.input_device_id)['name']}")
            print(f"  输出: {sd.query_devices(self.output_device_id)['name']}")
            print("\n请开始说话...\n")
            
            # 等待指定时间
            time.sleep(duration)
            
            # 停止流
            self.is_recording = False
            input_stream.stop()
            input_stream.close()
            output_stream.stop()
            output_stream.close()
            
            print(f"\n{'='*60}")
            print("测试完成！")
            print(f"{'='*60}")
            
        except KeyboardInterrupt:
            print("\n\n测试被用户中断")
            self.is_recording = False
            try:
                input_stream.stop()
                input_stream.close()
                output_stream.stop()
                output_stream.close()
            except:
                pass
        except Exception as e:
            print(f"\n错误: {e}")
            import traceback
            print(traceback.format_exc())
            self.is_recording = False
    
    def test_play(self, text="Hello, this is a test audio from Lark meeting simulator. Can you hear me?"):
        """
        生成并播放测试音频
        
        Args:
            text: 测试文本（默认英文）
        """
        try:
            # 生成测试音频
            wav_file = self.generate_test_audio(text, "output_test_reverse/lark_test.wav")
            
            # 播放到扬声器设备
            self.play_audio_to_device(wav_file)
            
            return wav_file
            
        except Exception as e:
            print(f"测试失败: {e}")
            import traceback
            print(traceback.format_exc())
            return None


def main():
    """
    测试主函数：提供两种测试模式
    """
    print("=" * 60)
    print("Lark会议模拟器 - 测试 ast_reverse_demo.py")
    print("=" * 60)
    print()
    print("使用说明:")
    print("1. 先启动 ast_reverse_demo.py（中文→英文翻译）")
    print("2. 再运行本程序")
    print("3. 选择测试模式：")
    print("   - 模式1: 麦克风实时测试（推荐）- 你对着麦克风说话")
    print("   - 模式2: 固定文本测试 - 播放预生成的中文音频")
    print()
    print("⚠️  音频路由: 你的麦克风 → CABLE Input → CABLE Output → ast_reverse_demo.py")
    print()
    
    # 选择测试模式
    print("请选择测试模式:")
    print("  1. 麦克风实时测试（对着麦克风说话）")
    print("  2. 固定文本测试（播放预生成的中文音频）")
    print()
    
    choice = input("请输入选项 (1 或 2，默认 1): ").strip() or "1"
    
    try:
        # 创建Lark模拟器
        simulator = LarkSimulator(sample_rate=16000, channels=1)
        
        if choice == "1":
            # 麦克风实时测试
            print("\n麦克风实时测试模式")
            duration = input("请输入录音时长（秒，默认 10）: ").strip() or "10"
            duration = int(duration)
            simulator.start_microphone_test(duration=duration)
            
        elif choice == "2":
            # 固定文本测试
            print("\n固定文本测试模式")
            # 测试文本（中文）
            test_text = """你好，这是来自Lark会议模拟器的测试音频。
如果你能听到这段语音，说明音频路由工作正常。
这个测试用于验证 ast_reverse_demo.py 是否正确输出到CABLE Input设备。
感谢你的测试！"""
            
            print("\n测试中文文本（将被翻译成英文）:")
            print(test_text)
            print()
            
            # 播放测试音频
            simulator.test_play(test_text)
        else:
            print("无效的选项，请重新运行程序")
            return
        
        print("\n测试完成！")
        
    except KeyboardInterrupt:
        print("\n\n测试被用户中断")
    except Exception as e:
        print(f"\n错误: {e}")
        import traceback
        print(f"详细错误信息:\n{traceback.format_exc()}")
    
    print("\n程序结束")


if __name__ == "__main__":
    try:
        import pyttsx3
        import sounddevice as sd
        import numpy as np
        import wave
    except ImportError as e:
        print(f"缺少依赖库: {e}")
        print("\n请安装以下依赖库:")
        print("pip install pyttsx3 sounddevice numpy scipy")
    
    main()
