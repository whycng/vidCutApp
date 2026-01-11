# VidCut - Auto Media Stitcher

[中文文档 (Chinese)](./README_CN.md)

VidCut is an automated media stitching tool designed to quickly generate music video compilations. It intelligently stitches audio and video assets, applies crossfade effects, and automatically adapts video duration to match the audio.

## Features

- **🎧 Smart Audio Mixing**: Automatically sorts files by name and applies **Crossfade** effects for seamless song transitions.
- **🎬 Video Loop Fill**: Sorts and concatenates videos. If videos are shorter than the audio, they automatically **loop** to fill the duration.
- **📺 Auto Normalization**: Scsles all videos to 1920x1080 (1080p) to prevent FFmpeg concatenation errors due to resolution mismatch.
- **🖥️ Modern GUI**: Dark-themed GUI based on PyQt6, intuitive and simple, with English/Chinese language switching.
- **🚀 Efficient**: Core logic powered by FFmpeg for stability and performance.

## Installation & Usage

### 1. Prerequisites
Ensure you have installed:
- **FFmpeg**: Must be added to your system PATH.
- **Python 3.10+**

Install Python dependencies:
```bash
pip install PyQt6 pyqtdarktheme
```

### 2. Run
Run in terminal:
```bash
python gui_app.py
```
Once started:
1. Select **Audio Folder** (mp3, wav, flac...).
2. Select **Video Folder** (mp4, mov...).
3. Adjust **Crossfade Duration** (default 3s).
4. Click **"START PROCESSING"**.

### 3. Output
The result `final_output.mp4` will be generated in the current directory.

## Build Standalone App

To package this tool into a standalone `.exe` (Windows) or executable for users without Python:

1. Install PyInstaller:
   ```bash
   pip install pyinstaller
   ```

2. Build:
   ```bash
   pyinstaller --noconsole --onefile --name "VidCut" --clean gui_app.py
   ```
   *Flags:*
   * `--noconsole`: Hides the terminal window.
   * `--onefile`: bundles everything into a single file.

3. Result:
   Find `VidCut.exe` in the `dist/` folder.
   
   *Note: Target machine still requires FFmpeg in PATH, or place `ffmpeg.exe` alongside the generated app.*

## License
MIT License
