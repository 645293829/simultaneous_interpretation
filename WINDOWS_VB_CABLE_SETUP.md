# Windows系统VB-Cable同声传译配置详细流程

## 场景说明
您不能开外放只能插耳麦，这个方案完美解决您的问题：
- 使用VB-Cable将Lark会议音频路由到程序
- 程序翻译后直接播放到您的耳麦
- 完全不需要使用外放扬声器

## 第一步：下载和安装VB-Cable

### 1. 下载VB-Cable
1. 打开浏览器，访问：https://vb-audio.com/Cable/
2. 找到「Windows」部分，点击「Download VB-Cable Driver (4.50MB)」
3. 下载后的文件名为：`VBCABLE_Driver_Pack43.zip`

### 2. 解压和安装
1. 右键点击下载的ZIP文件，选择「解压到当前文件夹」
2. 找到解压后的文件夹，右键点击 `VBCABLE_Setup_x64.exe`（如果您是64位系统）
3. 选择「以管理员身份运行」
4. 在用户账户控制(UAC)提示中点击「是」
5. 按照安装向导提示完成安装
6. 安装完成后，点击「立即重启」或稍后手动重启

## 第二步：检查虚拟音频设备是否安装成功

### 1. 查看设备管理器
1. 按下 `Win + X` 键，选择「设备管理器」
2. 在设备管理器中展开「声音、视频和游戏控制器」
3. 您应该能看到 `VB-Audio Virtual Cable` 设备

### 2. 查看音频设置
1. 右键点击任务栏的音量图标，选择「打开声音设置」
2. 点击「声音控制面板」
3. 在「录制」和「播放」选项卡中，您应该能看到：
   - 录制选项卡：VB-Audio Virtual Cable
   - 播放选项卡：VB-Audio Virtual Cable

## 第三步：配置Lark会议音频设置（关键步骤）

### ⚠️ 重要说明

本方案使用**两个Python程序**实现双向翻译：
- **`ast_realtime_demo.py`**：将Lark会议中**其他人说的英文**翻译成中文，输出到你的耳麦
- **`ast_reverse_demo.py`**：将你**说的中文**翻译成英文，输出到Lark会议让其他人听到

因此，Lark的音频配置需要特别注意：

| Lark设置项 | 正确配置 | 说明 |
|-----------|---------|------|
| **扬声器** | **物理扬声器/耳麦** | 你听到会议中原有的声音（英文） |
| **麦克风** | **CABLE Output** | 其他人听到你翻译后的声音（英文） |

### 1. 进入Lark会议音频设置

#### 方法一：在Lark会议中直接设置（推荐）
1. 打开Lark（飞书）应用
2. 进入会议或创建一个测试会议
3. 在会议界面的底部工具栏中，找到音频设置图标（通常是喇叭或麦克风形状）
4. 点击音频设置图标，选择「音频设置」或「设备选择」
5. 在**扬声器**选项中选择您的**物理扬声器或耳麦**（例如：Realtek Audio、耳机等）
6. 在**麦克风**选项中选择**「CABLE Output (VB-Audio Virtual Cable)」**

#### 方法二：在Lark应用全局设置中
1. 打开Lark（飞书）应用
2. 点击左上角的头像，选择「设置」
3. 可能需要在「视频会议」找到 代理服务器，点击下面小字进入设置
4. 在「扬声器」下拉菜单中，选择您的**物理扬声器或耳麦**
5. 在「麦克风」下拉菜单中，选择**「CABLE Output (VB-Audio Virtual Cable)」**
6. 点击「保存」或「应用」保存设置

### 2. 验证音频设置
1. 进入Lark会议
2. 点击底部工具栏的音频设置图标
3. 确保「扬声器」显示为您的**物理扬声器/耳麦**
4. 确保「麦克风」显示为**「CABLE Output (VB-Audio Virtual Cable)」**

## 第四步：配置系统音频监听

### 1. 设置监听设备（Windows 10/11新版本界面）
1. 右键点击任务栏的音量图标，选择「打开声音设置」
2. 在「输入」部分，点击「CABLE Output (VB-Audio Virtual Cable)」旁边的「设备属性」
3. 在设备属性窗口中，点击「其他设备属性」链接（位于窗口底部）
4. 这会打开传统的声音控制面板，切换到「监听」选项卡
5. 勾选「监听此设备」选项
6. 在「通过此设备播放」下拉菜单中选择您的**物理耳麦**（例如：Realtek Audio等）
7. 点击「确定」保存设置

### 备用方法（传统界面）
如果您看到的是传统界面：
1. 右键点击任务栏的音量图标，选择「播放设备」
2. 在播放设备窗口中，右键点击 `CABLE Output`，选择「属性」
3. 切换到「监听」选项卡
4. 勾选「监听此设备」选项
5. 选择您的物理耳麦作为播放设备

## 第五步：修改程序代码以支持虚拟音频设备

### 1. 查找虚拟音频设备
运行以下代码来查找虚拟音频设备：

```python
import sounddevice as sd
print(sd.query_devices())
```

### 2. 修改AudioCapture类

在 `ast_realtime_demo.py` 中修改AudioCapture类：

```python
import sounddevice as sd

class AudioCapture:
    """音频捕获类，支持虚拟音频设备"""
    
    def __init__(self):
        # 查找虚拟音频设备
        self.input_device = self._find_virtual_audio_device()
        print(f"使用音频设备: {sd.query_devices(self.input_device)}")
        
        # 音频配置
        self.sample_rate = 16000
        self.chunk_size = 3200  # 100ms
        self.audio_buffer = bytearray()
        
        # 启动音频捕获线程
        self.capture_thread = threading.Thread(target=self._capture_loop)
        self.running = False
        
    def _find_virtual_audio_device(self):
        """查找虚拟音频设备"""
        devices = sd.query_devices()
        
        # 首先查找VB-Cable虚拟设备
        for i, device in enumerate(devices):
            device_name = str(device['name']).lower()
            if 'cable' in device_name or 'virtual' in device_name:
                if device['max_input_channels'] > 0:
                    print(f"找到虚拟音频设备: {i} - {device['name']}")
                    return i
        
        # 如果没有找到虚拟设备，使用默认设备
        print("未找到虚拟音频设备，使用默认设备")
        return sd.default.device[0]
        
    def _capture_loop(self):
        """音频捕获线程"""
        try:
            with sd.InputStream(device=self.input_device, 
                              samplerate=self.sample_rate,
                              channels=1,
                              dtype='int16',
                              blocksize=self.chunk_size,
                              callback=self._audio_callback):
                
                while self.running:
                    time.sleep(0.01)
                    
        except Exception as e:
            print(f"音频捕获错误: {e}")
            
    def _audio_callback(self, indata, frames, time, status):
        """音频回调函数"""
        if status:
            print(f"音频状态警告: {status}")
            
        # 将音频数据添加到缓冲区
        audio_bytes = indata.tobytes()
        self.audio_buffer.extend(audio_bytes)
        
    def start(self):
        """开始音频捕获"""
        self.running = True
        self.capture_thread.start()
        print("音频捕获已启动")
        
    def stop(self):
        """停止音频捕获"""
        self.running = False
        if self.capture_thread.is_alive():
            self.capture_thread.join(timeout=1.0)
            print("音频捕获已停止")
            
    def get_audio_chunk(self):
        """获取音频数据块"""
        if len(self.audio_buffer) >= self.chunk_size:
            chunk = self.audio_buffer[:self.chunk_size]
            del self.audio_buffer[:self.chunk_size]
            return chunk
        return None
        
    def is_data_available(self):
        """检查是否有足够的数据可获取"""
        return len(self.audio_buffer) >= self.chunk_size
```

## 第六步：测试配置

### 1. 测试音频路由是否正常

#### 方法一：使用Windows音频测试工具
1. 打开「控制面板」→「声音」→「录制」选项卡
2. 右键点击 `VB-Audio Virtual Cable`，选择「属性」
3. 点击「级别」选项卡，确保音量已打开（滑块不为0）
4. 点击「监听」选项卡，勾选「监听此设备」，选择您的耳麦
5. 打开「播放」选项卡，右键点击 `CABLE Input`，选择「属性」
6. 点击「级别」选项卡，确保音量已打开

#### 方法二：运行测试程序
创建一个简单的测试程序：

```python
import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from ast_realtime_demo import AudioCapture

def test_audio_capture():
    """测试音频捕获"""
    print("正在初始化音频捕获...")
    capture = AudioCapture()
    
    print("正在启动音频捕获...")
    capture.start()
    
    print("等待音频数据...")
    import time
    time.sleep(5)
    
    print(f"音频缓冲区长度: {len(capture.audio_buffer)} bytes")
    
    if capture.is_data_available():
        chunk = capture.get_audio_chunk()
        print(f"成功获取音频块，大小: {len(chunk)} bytes")
    else:
        print("音频缓冲区数据不足，无法获取完整音频块")
        
    capture.stop()
    
if __name__ == "__main__":
    test_audio_capture()
```

### 2. 测试Lark会议音频路由

1. 打开Lark会议并加入
2. 在Lark中播放测试音频或说话
3. 在命令行中运行：
   ```bash
   python ast_realtime_demo.py
   ```
4. 观察控制台输出，检查是否成功获取到音频数据

## 第七步：运行双向同声传译程序

### ⚠️ 重要：必须同时启动两个程序

要实现完整的双向翻译功能，需要在**两个独立的终端窗口**中同时运行以下两个程序：

### 1. 启动 `ast_realtime_demo.py`（你听中文翻译）

这个程序负责：监听Lark会议中其他人说的英文 → 翻译成中文 → 输出到你的耳麦

```bash
python ast_realtime_demo.py
```

**程序行为：**
1. 从 CABLE Output 捕获Lark会议的音频（其他人说的英文）
2. 将英文翻译成中文
3. 翻译后的中文语音输出到你的耳麦

### 2. 启动 `ast_reverse_demo.py`（其他人听英文翻译）

这个程序负责：监听你的麦克风 → 将你说的中文翻译成英文 → 输出到Lark会议

```bash
python ast_reverse_demo.py
```

**程序行为：**
1. 从你的物理麦克风捕获你说的中文
2. 将中文翻译成英文
3. 翻译后的英文语音输出到 CABLE Input
4. Lark会议中的其他人会听到翻译后的英文

### 3. 完整的音频路由

```
┌─────────────────────────────────────────────────────────────────┐
│                      双向同声传译音频路由                         │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  【你说中文】                                                    │
│  你的麦克风 ───────► ast_reverse_demo.py ───────► CABLE Input   │
│                                                       │         │
│                                                       ▼         │
│                                              Lark会议(其他人听)  │
│                                                       │         │
│  【你听中文】                                        │         │
│  你的耳麦 ◄──────── ast_realtime_demo.py ◄──── CABLE Output   │
│                           ▲                                     │
│                           │                                     │
│                    Lark会议(其他人说)                            │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### 4. 停止程序
在两个终端窗口中分别按 `Ctrl + C` 来停止对应的程序。

## 第八步：解决常见问题

### 问题1：程序无法连接到服务器
- 检查您的网络连接是否正常
- 检查防火墙设置是否允许程序访问网络
- 检查API密钥是否正确

### 问题2：程序无法获取音频数据
- 检查虚拟音频设备是否正确安装
- **检查Lark会议音频设置是否正确**：
  - 麦克风必须设置为 `CABLE Output`（不是物理麦克风！）
  - 扬声器必须设置为物理扬声器/耳麦
- 检查系统音频监听是否正确配置
- 尝试重新启动程序

### 问题2a：`ast_reverse_demo.py` 无法捕获麦克风
- 确保 `ast_reverse_demo.py` 使用的是**物理麦克风**（不是CABLE设备）
- 检查麦克风权限是否已授予Python程序
- 尝试在系统声音设置中测试麦克风是否正常工作

### 问题2b：其他人听不到我的翻译后声音
- **检查Lark麦克风设置**：必须选择 `CABLE Output`，不能是物理麦克风
- 检查 `ast_reverse_demo.py` 是否已正常启动
- 检查 `ast_reverse_demo.py` 是否正确输出到 `CABLE Input`

### 问题3：耳麦中没有声音
- 检查耳麦是否已正确连接到计算机
- 检查耳麦音量是否已打开
- 检查系统音频监听设置是否正确

### 问题4：音频质量差或有延迟
- 确保Lark会议中的音频输出质量设置为「高」
- 尝试调整 `ast_realtime_demo.py` 中的 `chunk_size` 参数
- 检查计算机资源使用情况，关闭不必要的程序

## 第九步：优化配置

### 1. 调整音频捕获参数
在 `ast_realtime_demo.py` 中：
```python
# 减少延迟（可能会降低音频质量）
CHUNK_SIZE = 1600  # 50ms
SAMPLE_RATE = 16000

# 提高音频质量（可能会增加延迟）
CHUNK_SIZE = 6400  # 200ms
SAMPLE_RATE = 44100
```

### 2. 优化音频输出
如果您希望翻译后的音频直接播放到特定设备：
```python
import sounddevice as sd
sd.default.device = [input_device, output_device]
```

## 总结

通过以上详细配置，您可以实现Lark会议的同声传译功能，完全不需要使用外放扬声器。程序会将Lark会议中的英文音频翻译为中文，并直接播放到您的耳麦中，完美解决了您的场景需求。

如果您在配置过程中遇到任何问题，请参考文档中的"常见问题和解决方案"部分。
