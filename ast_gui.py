#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AST Translation GUI Application
实时会议同声传译 GUI 程序
"""

import customtkinter as ctk
from customtkinter import CTk, CTkButton, CTkLabel, CTkFrame
import threading
import asyncio
import sys
import os
import logging
import time

# 添加当前目录到路径，以便导入 ast_reverse_demo
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 从 ast_reverse_demo 导入必要的类和函数
from ast_reverse_demo import (
    Config as ReverseConfig,
    MicrophoneCapture, CableOutputPlayer,
    process_reverse_translation,
    set_stop_flag as set_reverse_stop_flag
)

# 从 ast_realtime_demo 导入必要的类和函数
from ast_realtime_demo import (
    Config as RealtimeConfig,
    AudioCapture, AudioPlayer,
    process_translation,
    set_stop_flag as set_realtime_stop_flag
)

# 设置主题
def setup_theme():
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")


class ASTGUI:
    def __init__(self):
        self.root = CTk()
        self.root.title("实时会议同声传译")
        self.root.geometry("550x500")
        self.root.resizable(False, False)
        
        # 当前运行模式
        self.current_mode = None
        self.running_task = None
        
        # 音频设备实例（中文→英文）
        self.audio_capture = None
        self.audio_player = None
        
        # 音频设备实例（英文→中文）
        self.audio_capture_en = None
        self.audio_player_en = None
        
        # 配置（中文→英文）
        self.config = ReverseConfig(
            ws_url="wss://openspeech.bytedance.com/api/v4/ast/v2/translate",
            app_key="9918575739",
            access_key="tnzTNzC8kYJTb2LipVWjP-kqSJBoT0bW",
            resource_id="volc.service_type.10053"
        )
        
        # 配置（英文→中文）
        self.config_en = RealtimeConfig(
            ws_url="wss://openspeech.bytedance.com/api/v4/ast/v2/translate",
            app_key="9918575739",
            access_key="tnzTNzC8kYJTb2LipVWjP-kqSJBoT0bW",
            resource_id="volc.service_type.10053"
        )
        
        self._create_ui()
    
    def _create_ui(self):
        """创建用户界面"""
        # 标题
        title_label = CTkLabel(
            self.root, 
            text="实时会议同声传译",
            font=("Microsoft YaHei", 24, "bold")
        )
        title_label.pack(pady=30)
        
        # 副标题
        subtitle_label = CTkLabel(
            self.root,
            text="请选择翻译模式",
            font=("Microsoft YaHei", 14)
        )
        subtitle_label.pack(pady=10)
        
        # 按钮容器
        self.button_frame = CTkFrame(self.root)
        self.button_frame.pack(pady=30, padx=40, fill="both", expand=True)
        
        # 按钮1: 英文 --> 中文 (听别人说)
        self.btn_en_to_zh = CTkButton(
            self.button_frame,
            text="英文 → 中文\n(听别人说)",
            font=("Microsoft YaHei", 18, "bold"),
            height=100,
            command=self._on_en_to_zh_click
        )
        self.btn_en_to_zh.pack(pady=15, padx=30, fill="x")
        
        # 按钮2: 中文 --> 英文 (自己说)
        self.btn_zh_to_en = CTkButton(
            self.button_frame,
            text="中文 → 英文\n(自己说，别人听英文)",
            font=("Microsoft YaHei", 18, "bold"),
            height=100,
            command=self._on_zh_to_en_click
        )
        self.btn_zh_to_en.pack(pady=15, padx=30, fill="x")
        
        # 停止按钮（初始隐藏，放在 button_frame 中）
        self.btn_stop = CTkButton(
            self.button_frame,
            text="停止",
            font=("Microsoft YaHei", 16, "bold"),
            height=100,
            fg_color="red",
            hover_color="darkred",
            command=self._on_stop_click
        )
        
        # 状态标签
        self.status_label = CTkLabel(
            self.root,
            text="就绪",
            font=("Microsoft YaHei", 12),
            text_color="gray"
        )
        self.status_label.pack(pady=20)
    
    def _on_en_to_zh_click(self):
        """英文 -> 中文 按钮点击"""
        self.current_mode = "en_to_zh"
        self._show_stop_button()
        self._update_status("正在运行: 英文 → 中文 (听别人说)")
        
        # 在后台线程运行翻译任务
        self.running_task = threading.Thread(target=self._run_en_to_zh)
        self.running_task.daemon = True
        self.running_task.start()
    
    def _on_zh_to_en_click(self):
        """中文 -> 英文 按钮点击"""
        self.current_mode = "zh_to_en"
        self._show_stop_button()
        self._update_status("正在运行: 中文 → 英文 (自己说，别人听英文)")
        
        # 在后台线程运行翻译任务
        self.running_task = threading.Thread(target=self._run_zh_to_en)
        self.running_task.daemon = True
        self.running_task.start()
    
    def _on_stop_click(self):
        """停止按钮点击"""
        self._update_status("正在停止...")
        
        # 根据当前模式设置对应的停止标志
        if self.current_mode == "zh_to_en":
            set_reverse_stop_flag()  # 停止中文→英文
        elif self.current_mode == "en_to_zh":
            set_realtime_stop_flag()  # 停止英文→中文
        
        self.current_mode = None
        
        # 停止音频设备（中文→英文）
        if self.audio_capture:
            try:
                asyncio.run(self.audio_capture.stop_capture())
            except:
                pass
            self.audio_capture = None
        
        if self.audio_player:
            try:
                self.audio_player.stop()
            except:
                pass
            self.audio_player = None
        
        # 停止音频设备（英文→中文）
        if self.audio_capture_en:
            try:
                asyncio.run(self.audio_capture_en.stop_capture())
            except:
                pass
            self.audio_capture_en = None
        
        if self.audio_player_en:
            try:
                self.audio_player_en.stop()
            except:
                pass
            self.audio_player_en = None
        
        self._show_main_buttons()
        self._update_status("已停止")
    
    def _show_stop_button(self):
        """显示停止按钮，隐藏主按钮"""
        self.btn_en_to_zh.pack_forget()
        self.btn_zh_to_en.pack_forget()
        self.btn_stop.pack(pady=15, padx=30, fill="x")
    
    def _show_main_buttons(self):
        """显示主按钮，隐藏停止按钮"""
        self.btn_stop.pack_forget()
        self.btn_en_to_zh.pack(pady=15, padx=30, fill="x")
        self.btn_zh_to_en.pack(pady=15, padx=30, fill="x")
    
    def _update_status(self, message: str):
        """更新状态标签"""
        self.status_label.configure(text=message)
    
    def _run_en_to_zh(self):
        """运行英文到中文翻译"""
        print("启动英文 → 中文翻译模式")
        
        try:
            # 创建音频捕获和播放实例
            self.audio_capture_en = AudioCapture()
            out_dir = "output2"
            self.audio_player_en = AudioPlayer(out_dir=out_dir)
            
            # 在新的事件循环中运行异步翻译任务
            asyncio.run(self._en_to_zh_async(out_dir))
            
        except Exception as e:
            logging.error(f"英文→中文翻译错误: {e}")
            self._update_status(f"错误: {str(e)}")
    
    async def _en_to_zh_async(self, out_dir: str):
        """异步运行英文到中文翻译"""
        try:
            await process_translation(
                self.config_en, 
                self.audio_capture_en, 
                self.audio_player_en, 
                out_dir=out_dir
            )
        except Exception as e:
            logging.error(f"翻译过程错误: {e}")
            raise
    
    def _run_zh_to_en(self):
        """运行中文到英文翻译"""
        print("启动中文 → 英文翻译模式")
        
        try:
            # 创建麦克风捕获和CABLE输出实例
            self.audio_capture = MicrophoneCapture()
            self.audio_player = CableOutputPlayer()
            
            # 在新的事件循环中运行异步翻译任务
            asyncio.run(self._zh_to_en_async())
            
        except Exception as e:
            logging.error(f"中文→英文翻译错误: {e}")
            self._update_status(f"错误: {str(e)}")
    
    async def _zh_to_en_async(self):
        """异步运行中文到英文翻译"""
        try:
            await process_reverse_translation(
                self.config, 
                self.audio_capture, 
                self.audio_player
            )
        except Exception as e:
            logging.error(f"翻译过程错误: {e}")
            raise
    
    def run(self):
        """运行应用程序"""
        self.root.mainloop()


def main():
    setup_theme()
    app = ASTGUI()
    app.run()


if __name__ == "__main__":
    main()
