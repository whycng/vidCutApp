# VidCut - Automatic Media Stitcher

一个简单的 Python 脚本，用于自动按文件名顺序拼接音频和视频素材。

## 功能特点 (Features)

- **智能音频拼接**：按文件名排序，自动应用**淡入淡出 (Crossfade)** 效果，实现无缝切歌，音乐不断。
- **视频自动填充**：视频按文件名排序拼接，并自动**循环播放**以填满音频的总时长。
- **自动规格化**：所有视频自动缩放并等比填充到 1080p (1920x1080)，防止分辨率不一致导致的拼接失败。
- **纯粹**：仅依赖 FFmpeg，无复杂的 Python 库依赖。

## 使用方法 (Usage)

1. **环境准备**：
   确保系统已安装 `ffmpeg` (将其添加到 PATH) 和 `python`。

2. **放置素材**：
   运行一次脚本以生成文件夹，或手动创建：
   - `./audio/` : 放入你的 mp3/wav/flac 音乐文件。
   - `./video/` : 放入你的 mp4/mov 视频素材。

   *提示：文件会按照名称排序，建议使用 `01.mp3`, `02.mp3` 这种命名方式来控制顺序。*

3. **运行**：
   ```bash
   python media_stitcher.py
   ```
   程序运行后会在当前目录生成 `final_output.mp4`。

## 配置 (Configuration)

你可以直接编辑 `media_stitcher.py` 顶部的配置区域来修改效果：

```python
# --- Audio Stitching Configuration ---
CROSSFADE_DURATION = 3   # 混音重叠时长（秒）
CROSSFADE_CURVE = "tri"  # 淡入淡出曲线 (tri, qsine, esine, log, lin)
```

## 未来计划 (Roadmap)

我们计划将此工具进化为更强大的桌面应用：

- [x] 基础音频视频拼接 cli 脚本
- [ ] **GUI 界面**：开发基于 PyQt 或 Tkinter 的图形界面，拖拽文件即可操作。
- [ ] **可视化波形**：在 GUI 中显示音频波形，支持手动调整拼接点。
- [ ] **多轨道支持**：支持多个视频轨道和画中画效果。
- [ ] **打包发布**：封装为 `.exe` 或 `.app`，无需安装 Python 环境即可使用。

## License

MIT
