#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试类：将英文文本转换为语音并播放到CABLE Output设备
用于模拟Lark会议音频输出，测试程序的音频捕获功能
"""

import time
import pyttsx3
import sounddevice as sd
import numpy as np
import wave
import os


class VoiceGenerator:
    """
    语音生成类：将文本转换为语音并播放到指定的音频设备
    """
    
    def __init__(self, device_name="CABLE Input", sample_rate=16000, channels=1):
        """
        初始化语音生成器
        
        Args:
            device_name: 目标音频设备名称（默认CABLE Input）
            sample_rate: 采样率（默认16000Hz）
            channels: 声道数（默认单声道）
        """
        self.sample_rate = sample_rate
        self.channels = channels
        self.device_id = self._find_output_device(device_name)
        
        if self.device_id is None:
            raise Exception(f"未找到音频设备: {device_name}")
        
        print(f"使用音频设备: {sd.query_devices(self.device_id)}")
        
        # 初始化文本转语音引擎
        self.engine = self._init_tts_engine()
        
    def _find_output_device(self, device_name):
        """查找指定名称的音频输出设备"""
        devices = sd.query_devices()
        for i, device in enumerate(devices):
            if device['max_output_channels'] > 0 and device_name in device['name']:
                print(f"找到音频设备: {i} - {device['name']}")
                return i
        
        print("设备列表:")
        for i, device in enumerate(devices):
            if device['max_output_channels'] > 0:
                print(f"{i}: {device['name']}")
                
        return None
        
    def _init_tts_engine(self):
        """初始化文本转语音引擎"""
        engine = pyttsx3.init()
        
        # 设置语音属性
        voices = engine.getProperty('voices')
        engine.setProperty('rate', 150)  # 语速
        engine.setProperty('volume', 1.0)  # 音量
        
        # 选择英文语音
        for voice in voices:
            if 'english' in voice.languages or 'en' in voice.languages:
                engine.setProperty('voice', voice.id)
                print(f"使用语音: {voice.name} ({voice.languages})")
                break
                
        return engine
        
    def text_to_wav(self, text, output_file="test_audio.wav"):
        """
        将文本转换为WAV文件
        
        Args:
            text: 要转换的文本
            output_file: 输出的WAV文件名
            
        Returns:
            生成的WAV文件路径
        """
        # 使用pyttsx3将文本转换为WAV
        self.engine.save_to_file(text, output_file)
        self.engine.runAndWait()
        
        # 检查文件是否生成成功
        if os.path.exists(output_file):
            print(f"WAV文件已生成: {output_file}")
            return output_file
        else:
            raise Exception("无法生成WAV文件")
            
    def play_wav_to_device(self, wav_file):
        """
        播放WAV文件到指定的音频设备
        
        Args:
            wav_file: WAV文件路径
        """
        # 读取WAV文件
        with wave.open(wav_file, 'rb') as wf:
            num_channels = wf.getnchannels()
            sample_width = wf.getsampwidth()
            framerate = wf.getframerate()
            nframes = wf.getnframes()
            
            print(f"WAV文件信息: {num_channels}声道, {sample_width}字节, {framerate}Hz, {nframes}帧")
            
            # 读取音频数据
            audio_data = wf.readframes(nframes)
            audio_array = np.frombuffer(audio_data, dtype=np.int16)
            
            # 调整到16000Hz采样率
            if framerate != self.sample_rate:
                print(f"重采样到 {self.sample_rate}Hz")
                from scipy import signal
                audio_array = signal.resample(audio_array, int(len(audio_array) * self.sample_rate / framerate))
            
            # 转换为int16类型
            audio_array = audio_array.astype(np.int16)
            
            # 如果是多声道音频，转换为单声道
            if num_channels > 1:
                audio_array = audio_array.reshape(-1, num_channels).mean(axis=1).astype(np.int16)
            
            # 降低音量到1%（避免盖过翻译后的音频）
            volume_factor = 0.1
            audio_array = (audio_array * volume_factor).astype(np.int16)
            
            # 播放音频
            print(f"开始播放音频到CABLE Input设备...（音量已降低到{int(volume_factor*100)}%）")
            sd.play(audio_array, samplerate=self.sample_rate, device=self.device_id)
            
            # 等待播放完成
            duration = len(audio_array) / self.sample_rate
            print(f"预计播放时间: {duration:.2f}秒")
            time.sleep(duration + 0.5)  # 等待播放完成
            
            print("音频播放完成")
            
    def text_to_speech_and_play(self, text, output_file="test_audio.wav"):
        """
        将文本转换为语音并直接播放到指定设备
        
        Args:
            text: 要转换的文本
            output_file: 临时WAV文件路径
        """
        try:
            # 生成WAV文件
            wav_file = self.text_to_wav(text, output_file)
            
            # 播放到设备
            self.play_wav_to_device(wav_file)
            
            return wav_file
        except Exception as e:
            print(f"错误: {e}")
            import traceback
            print(f"详细错误信息: {traceback.format_exc()}")
            return None
        finally:
            # 清理临时文件
            if os.path.exists(output_file):
                try:
                    os.remove(output_file)
                except Exception as e:
                    print(f"无法删除临时文件: {e}")


def main():
    """
    测试主函数：将英文文本转换为语音并播放到CABLE Input设备
    用于模拟Lark会议音频输出
    """
    # 测试文本
    test_text = """Let me update the testing progress. 
As of now, POS testing is at 90 percent, and UW testing is at 50 percent. 
M1 phase acceptance is nearly finished, and we plan to finish M1 phase testing by next Tuesday. 
Also, the test2 environment is ready, we'll just do a quick smoke test to make sure there are no blocking issues.  
We’ll run the demo test cases on the test2 environment next week. 
--- Alright, that's all. Thanks!"""
    
    print("=" * 50)
    print("英文测试文本:")
    print(test_text)
    print("=" * 50)
    print()
    
    try:
        # 创建语音生成器
        generator = VoiceGenerator()
        
        # 直接播放文本到CABLE Input
        generator.text_to_speech_and_play(test_text)
        
        print("\n测试完成！音频已播放到CABLE Input设备")
        
    except Exception as e:
        print(f"\n错误: {e}")
        import traceback
        print(f"详细错误信息:\n{traceback.format_exc()}")
        
    print("\n测试程序结束")


if __name__ == "__main__":
    # 检查依赖库是否已安装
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
