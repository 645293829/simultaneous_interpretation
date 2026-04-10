#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PyInstaller Build Script for AST Translation GUI
打包脚本：将 GUI 程序打包成可执行文件

使用方法:
    python build_exe.py

打包后的文件将在 dist/ 目录中
"""

import PyInstaller.__main__
import os
import sys
import shutil


def clean_build_dirs():
    """清理构建目录"""
    dirs_to_remove = ['build', 'dist']
    for dir_name in dirs_to_remove:
        if os.path.exists(dir_name):
            print(f"清理 {dir_name}/ 目录...")
            shutil.rmtree(dir_name)
    
    # 删除 .spec 文件
    for file in os.listdir('.'):
        if file.endswith('.spec'):
            print(f"删除 {file}...")
            os.remove(file)


def build_exe():
    """构建可执行文件"""
    
    # 获取当前目录
    current_dir = os.path.dirname(os.path.abspath(__file__))
    
    # PyInstaller 参数
    args = [
        'ast_gui.py',                          # 主程序入口
        '--name=AST_Translation',              # 输出文件名
        '--onefile',                           # 打包成单个文件
        '--windowed',                          # 使用窗口模式（无控制台）
        '--noconfirm',                         # 不确认覆盖
        '--clean',                             # 清理临时文件
        
        # 添加数据文件
        f'--add-data={current_dir}/python_protogen;python_protogen',
        f'--add-data={current_dir}/protos;protos',
        
        # 隐藏导入
        '--hidden-import=customtkinter',
        '--hidden-import=websockets',
        '--hidden-import=websockets.legacy',
        '--hidden-import=websockets.legacy.client',
        '--hidden-import=google.protobuf',
        '--hidden-import=google.protobuf.json_format',
        '--hidden-import=sounddevice',
        '--hidden-import=soundfile',
        '--hidden-import=numpy',
        '--hidden-import=numpy.core._dtype_ctypes',
        '--hidden-import=numpy.core._multiarray_umath',
        '--hidden-import=grpc',
        '--hidden-import=grpcio',
        '--hidden-import=scipy',
        
        # 收集所有子模块
        '--collect-all=customtkinter',
        '--collect-all=websockets',
        '--collect-all=google.protobuf',
        '--collect-all=numpy',
        '--collect-all=scipy',
        
        # 图标（如果有的话）
        # '--icon=icon.ico',
        
        # 包含数据文件
        '--copy-metadata=numpy',
        '--copy-metadata=scipy',
    ]
    
    print("开始打包...")
    print(f"参数: {' '.join(args)}")
    print()
    
    PyInstaller.__main__.run(args)
    
    print()
    print("=" * 60)
    print("打包完成!")
    print(f"可执行文件位置: {os.path.join(current_dir, 'dist', 'AST_Translation.exe')}")
    print("=" * 60)


def main():
    """主函数"""
    print("AST Translation GUI 打包工具")
    print("=" * 60)
    
    # 清理旧的构建文件
    clean_build_dirs()
    
    # 构建可执行文件
    build_exe()


if __name__ == "__main__":
    main()
