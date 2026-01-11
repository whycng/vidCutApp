# VidCut - 自动音视频拼接工具

VidCut 是一个功能强大的全自动媒体拼接工具，专为快速生成音乐混剪视频而设计。它能够自动将音频与视频素材进行智能拼接，处理淡入淡出效果，并自动适配时长。

## 主要功能 (Features)

- **🎧 智能音频混音**：按文件名排序，自动应用**淡入淡出 (Crossfade)** 效果，实现无缝切歌，音乐不断。
- **🎬 视频自动填充**：视频按文件名排序拼接，如果总时长不足，会自动**循环播放**以填满音频的总时长。
- **📺 1080p 自动规格化**：所有视频自动缩放并等比填充到 1920x1080，防止分辨率不一致导致的拼接失败。
- **🖥️ 现代化 GUI 界面**：基于 PyQt6 的暗色主题界面，操作简单直观，支持中英文切换。
- **🚀 纯粹高效**：核心依托于 FFmpeg，稳定可靠。

## 安装与使用 (Usage)

### 1. 环境准备
确保系统已安装：
- **FFmpeg**: 必须配置到系统 PATH 环境变量中。
- **Python 3.10+**

安装 Python 依赖：
```bash
pip install PyQt6 pyqtdarktheme
```

### 2. 运行程序
在终端运行：
```bash
python gui_app.py
```
程序启动后，你可以：
1. 选择**音频文件夹**（支持 mp3, wav, flac...）。
2. 选择**视频文件夹**（支持 mp4, mov...）。
3. 调整**混音时长**（默认 3 秒）。
4. 点击 **"开始处理"**。

### 3. 输出
处理完成后，`final_output.mp4` 将生成在程序运行目录下。

## 打包为独立软件 (Build Standalone App)

如果你想把这个工具分享给没有安装 Python 的朋友，可以使用 `PyInstaller` 将其打包为单一的 `.exe` 文件。

### 步骤：

1. 安装 PyInstaller：
   ```bash
   pip install pyinstaller
   ```

2. 执行打包命令：
   ```bash
   pyinstaller --noconsole --onefile --name "VidCut" --clean gui_app.py
   ```
   *参数说明：*
   * `--noconsole`: 不显示黑色命令行窗口。
   * `--onefile`: 生成单个 .exe 文件。
   * `--name "VidCut"`: 指定生成的程序名称。

3. 获取软件：
   打包完成后，在 `dist/` 文件夹下找到 `VidCut.exe` 即可。
   
   *注意：用户的电脑上仍然需要安装 FFmpeg 才能正常运行，或者你可以把 FFmpeg.exe 和 VidCut.exe 放在一起。*

## 开源协议
MIT License
