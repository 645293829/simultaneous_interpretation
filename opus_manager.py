#!/usr/bin/env python3
"""
Opus音频文件管理工具
提供播放、合并、转换等功能
"""

import os
import sys
import subprocess
import soundfile as sf
import sounddevice as sd
import numpy as np
from datetime import datetime


class OpusManager:
    """Opus音频文件管理类"""
    
    def __init__(self, output_dir="output2"):
        """
        初始化Opus管理器
        
        Args:
            output_dir: 输出目录
        """
        self.output_dir = output_dir
        self.audio_files = self._get_audio_files()
    
    def _get_audio_files(self):
        """获取输出目录下所有音频文件（Opus和WAV）"""
        if not os.path.exists(self.output_dir):
            return []
        
        files = [f for f in os.listdir(self.output_dir) if f.endswith(('.opus', '.wav'))]
        files.sort()  # 按文件名排序（按时间戳排序）
        return files
    
    def list_files(self):
        """列出所有音频文件信息"""
        print(f"输出目录: {os.path.abspath(self.output_dir)}")
        print(f"音频文件数量: {len(self.audio_files)}")
        print()
        
        if not self.audio_files:
            print("没有找到音频文件")
            return
        
        print("文件名\t\t\t\t\t\t时长(s)\t\t大小(bytes)")
        print("-" * 80)
        
        total_duration = 0.0
        total_size = 0
        
        for filename in self.audio_files:
            file_path = os.path.join(self.output_dir, filename)
            
            try:
                data, samplerate = sf.read(file_path)
                duration = len(data) / samplerate
                size = os.path.getsize(file_path)
                
                print(f"{filename:50}\t{duration:.2f}\t\t{size:8}")
                total_duration += duration
                total_size += size
            except Exception as e:
                print(f"{filename:50}\tError: {str(e)}")
        
        print("-" * 80)
        print(f"总计\t\t\t\t\t\t{total_duration:.2f}\t\t{total_size:8}")
    
    def play_file(self, filename=None, index=0):
        """
        播放音频文件
        
        Args:
            filename: 文件名
            index: 文件索引
        """
        if not self.audio_files:
            print("没有找到音频文件")
            return
        
        if filename:
            if filename not in self.audio_files:
                print(f"未找到文件: {filename}")
                return
            file_path = os.path.join(self.output_dir, filename)
        else:
            if index < 0 or index >= len(self.audio_files):
                print(f"无效的索引: {index}")
                return
            filename = self.audio_files[index]
            file_path = os.path.join(self.output_dir, filename)
        
        print(f"正在播放: {filename}")
        
        try:
            # 使用ffplay播放音频文件
            command = ["ffplay", "-nodisp", "-autoexit", str(file_path)]
            
            print("播放中... 按 Ctrl+C 停止播放")
            
            process = subprocess.Popen(command, 
                                      stdout=subprocess.DEVNULL, 
                                      stderr=subprocess.DEVNULL,
                                      shell=True)
            
            try:
                process.wait()
            except KeyboardInterrupt:
                process.terminate()
                print("\n播放已停止")
            else:
                print("播放完成")
                
        except KeyboardInterrupt:
            print("\n播放已停止")
        except Exception as e:
            print(f"播放失败: {str(e)}")
    
    def play_all(self):
        """播放所有音频文件"""
        if not self.audio_files:
            print("没有找到音频文件")
            return
        
        print(f"正在播放所有 {len(self.audio_files)} 个文件...")
        
        for i, filename in enumerate(self.audio_files):
            print(f"\n文件 {i+1}/{len(self.audio_files)}: {filename}")
            self.play_file(filename)
            import time
            time.sleep(0.5)  # 播放间隔
    
    def merge_files(self, output_filename=None):
        """合并所有音频文件为一个文件"""
        if not self.audio_files:
            print("没有找到音频文件")
            return
        
        if not output_filename:
            timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
            output_filename = f"merged_{timestamp}.wav"
        
        output_path = os.path.join(self.output_dir, output_filename)
        
        print(f"正在合并 {len(self.audio_files)} 个音频文件到: {output_path}")
        
        try:
            # 使用soundfile解码所有音频文件，然后合并为PCM，最后保存
            print("正在解码所有音频文件...")
            
            all_audio_data = []
            samplerate = None
            
            for i, filename in enumerate(self.audio_files):
                file_path = os.path.join(self.output_dir, filename)
                try:
                    data, rate = sf.read(file_path)
                    if samplerate is None:
                        samplerate = rate
                    elif samplerate != rate:
                        # 如果采样率不同，需要重采样
                        from scipy import signal
                        data = signal.resample(data, int(len(data) * samplerate / rate))
                    all_audio_data.append(data)
                    print(f"  已处理: {filename} ({i+1}/{len(self.audio_files)})")
                except Exception as e:
                    print(f"  读取失败 {filename}: {str(e)}")
            
            if not all_audio_data:
                print("错误: 没有成功读取任何音频文件")
                return
            
            # 合并所有音频数据
            print("正在合并音频数据...")
            merged_audio = np.concatenate(all_audio_data)
            
            # 保存为WAV文件
            print("正在保存合并后的WAV文件...")
            sf.write(output_path, merged_audio, samplerate, format='WAV', subtype='PCM_16')
            
            print(f"合并成功! 输出文件: {output_path}")
            print(f"文件大小: {os.path.getsize(output_path):,} 字节")
            print(f"总时长: {len(merged_audio) / samplerate:.2f} 秒")
            
            # 更新文件列表
            self.audio_files = self._get_audio_files()
            
        except Exception as e:
            print(f"合并失败: {str(e)}")
            import traceback
            print(f"详细错误信息:\n{traceback.format_exc()}")
    
    def convert_to_wav(self, filename=None, index=0):
        """转换为WAV格式（无损）"""
        if not self.audio_files:
            print("没有找到音频文件")
            return
        
        if filename:
            if filename not in self.audio_files:
                print(f"未找到文件: {filename}")
                return
            file_path = os.path.join(self.output_dir, filename)
        else:
            if index < 0 or index >= len(self.audio_files):
                print(f"无效的索引: {index}")
                return
            filename = self.audio_files[index]
            file_path = os.path.join(self.output_dir, filename)
        
        # 如果已经是WAV，不需要转换
        if filename.endswith('.wav'):
            print(f"文件已经是WAV格式: {filename}")
            return
        
        output_path = os.path.splitext(file_path)[0] + ".wav"
        
        try:
            data, samplerate = sf.read(file_path)
            sf.write(output_path, data, samplerate, subtype='PCM_16')
            
            print(f"转换成功!")
            print(f"源文件: {filename}")
            print(f"目标文件: {os.path.basename(output_path)}")
            print(f"源大小: {os.path.getsize(file_path)} 字节")
            print(f"目标大小: {os.path.getsize(output_path)} 字节")
            
        except Exception as e:
            print(f"转换失败: {str(e)}")
    
    def clean_old_files(self, max_age_hours=24):
        """清理旧的音频文件"""
        if not self.audio_files:
            print("没有找到音频文件")
            return
        
        from datetime import datetime, timedelta
        
        cutoff_time = datetime.now() - timedelta(hours=max_age_hours)
        removed_count = 0
        
        for filename in self.audio_files:
            file_path = os.path.join(self.output_dir, filename)
            file_mod_time = datetime.fromtimestamp(os.path.getmtime(file_path))
            
            if file_mod_time < cutoff_time:
                try:
                    os.remove(file_path)
                    print(f"已删除: {filename}")
                    removed_count += 1
                except Exception as e:
                    print(f"删除失败 {filename}: {str(e)}")
        
        # 更新文件列表
        self.audio_files = self._get_audio_files()
        
        if removed_count > 0:
            print(f"共删除 {removed_count} 个旧文件")
        else:
            print("没有旧文件需要删除")


def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Opus音频文件管理工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python opus_manager.py list
  python opus_manager.py play
  python opus_manager.py play --index 5
  python opus_manager.py play --file translate_audio_1775630558684_00008.opus
  python opus_manager.py merge
  python opus_manager.py convert --index 0
  python opus_manager.py clean --hours 12
        """
    )
    
    subparsers = parser.add_subparsers(title="操作命令", dest="command")
    
    # 列出文件命令
    list_parser = subparsers.add_parser("list", help="列出所有Opus文件")
    
    # 播放命令
    play_parser = subparsers.add_parser("play", help="播放Opus文件")
    play_group = play_parser.add_mutually_exclusive_group()
    play_group.add_argument("--index", type=int, help="文件索引")
    play_group.add_argument("--file", type=str, help="文件名")
    
    # 播放所有命令
    play_all_parser = subparsers.add_parser("play_all", help="播放所有Opus文件")
    
    # 合并命令
    merge_parser = subparsers.add_parser("merge", help="合并所有Opus文件")
    merge_parser.add_argument("output", nargs='?', help="输出文件名")
    
    # 转换命令
    convert_parser = subparsers.add_parser("convert", help="转换为WAV格式")
    convert_group = convert_parser.add_mutually_exclusive_group()
    convert_group.add_argument("--index", type=int, help="文件索引")
    convert_group.add_argument("--file", type=str, help="文件名")
    
    # 清理命令
    clean_parser = subparsers.add_parser("clean", help="清理旧文件")
    clean_parser.add_argument("--hours", type=int, default=24, 
                          help="保留时间（小时，默认24小时）")
    
    args = parser.parse_args()
    
    # 创建管理器
    manager = OpusManager()
    
    # 如果没有指定命令，默认合并并播放完整音频
    if len(sys.argv) == 1:
        print("未指定命令，默认合并音频文件并播放...")
        merged_file = "complete_translation.opus"
        
        # 检查是否已存在合并后的文件
        if not os.path.exists(os.path.join(manager.output_dir, merged_file)):
            print("正在合并音频文件...")
            manager.merge_files(merged_file)
        
        print("正在播放完整音频...")
        manager.play_file(merged_file)
        
        return
    
    # 执行其他命令
    if args.command == "list":
        manager.list_files()
    elif args.command == "play":
        if args.file:
            manager.play_file(filename=args.file)
        elif args.index is not None:
            manager.play_file(index=args.index)
        else:
            manager.play_file()
    elif args.command == "play_all":
        manager.play_all()
    elif args.command == "merge":
        manager.merge_files(args.output)
    elif args.command == "convert":
        if args.file:
            manager.convert_to_wav(filename=args.file)
        elif args.index is not None:
            manager.convert_to_wav(index=args.index)
        else:
            manager.convert_to_wav()
    elif args.command == "clean":
        manager.clean_old_files(args.hours)
    else:
        parser.print_help()



if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n操作已取消")
    except Exception as e:
        print(f"错误: {str(e)}")
        sys.exit(1)
