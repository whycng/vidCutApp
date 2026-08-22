# VidCut - Auto Media Stitcher

[中文文档 (Chinese)](./README_CN.md)

VidCut is an automated media stitching tool designed to quickly generate music video compilations. It intelligently stitches audio and video assets, applies crossfade effects, and automatically adapts video duration to match the audio.

## Features

- **🎧 Smart Audio Mixing**: Automatically sorts files by name and applies **Crossfade** effects for seamless song transitions.
- **⏱️ Dual Length Control**: Choose what determines the final video length — *audio length (video loops to fill)* or *video length (audio loops to fill)*.
- **🔁 Click-free Looping**: The non-dominant track automatically **loops** to fill the total duration; audio loop seams are crossfaded so music keeps flowing without clicks.
- **📺 Auto Normalization**: Scales all videos to a target resolution (presets incl. 1920x1080, 1280x720, 9:16 vertical, 4K, or custom) to prevent FFmpeg concatenation errors.
- **🎚️ Independent Volumes**: Mix the video clips' own soundtrack and the music at separate volumes (0–200% each) — no more hard-muting the video. Falls back to music-only when clips have no audio track.
- **🔊 Loudness Equalize**: Optionally normalizes the music to a consistent loudness (EBU R128, -16 LUFS) so songs don't jump in volume.
- **🎞️ Fade In/Out**: The finished video fades in at the start and fades out at the end for a clean beginning and ending.
- **📁 Output Control**: Choose the output file path/name and resolution preset (16:9, 9:16 vertical, 4K, custom). Existing output files are **auto-renamed** ("name (2).mp4") instead of overwritten.
- **👁️ Source Preview**: Scan the input folders to see file counts and total durations before processing.
- **💾 Remembers Settings**: Your folders, volumes, mode, resolution and language are saved next to the app (settings.ini) and restored next launch.
- **⏹️ Cancel & Progress**: Real-time progress bar driven by FFmpeg's own stats, plus a working Cancel button that stops the current run and cleans up.
- **🔔 Done Actions**: Beep on completion, with "Open Folder" / "Play" buttons in the result dialog.
- **🖥️ Modern GUI**: Dark-themed GUI based on PyQt6, intuitive and simple, with English/Chinese language switching.
- **🚀 Efficient**: Core logic powered by FFmpeg for stability and performance.

## Roadmap & Future Vision 🚀

Our goal is to create the ultimate tool for "Quirky & Loop" music videos, focusing on **DJ Transitions** and **Beat Sync**:

### Phase 1: Enhanced Core (Current)
- [x] CLI Script with Crossfade
- [x] GUI with Drag & Drop
- [x] Auto-Looping Video

### Phase 2: DJ Transition Mode
- [ ] **🎹 Auto BPM Sync**: Analyze and match the BPM of songs for seamless, professional DJ-style transitions.
- [ ] **🌊 Interactive Waveforms**: Drag waveforms to align the "Drop" perfectly, rather than just guessing the time.
- [ ] **🎚️ DJ Effects**: Add Echo Out, Filter Sweep, and Vinyl Brake transitions.

### Phase 3: "Quirky" Video Enhancements
- [ ] **🎵 Auto Beat-Sync**: Detect beats and automatically cut or loop video clips on the beat.
- [ ] **🎞️ Random/Ghost Mode**: Randomly grab clips and repeat them rapidly for "Ghost/Meme" video effects.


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
4. Pick a **Length Control** mode: *Audio length* (video loops to fill the audio, default) or *Video length* (audio loops to fill the video).
5. Set **Output File** path and **Resolution** (16:9, 9:16 vertical, 4K, or custom), plus **Video Sound** / **Music Volume** (0–200%) and the **Fade** / **Loudness** options.
6. Optional: click **Scan Sources** to preview the file counts and total durations.
7. Click **"START PROCESSING"** — watch the progress bar, or hit **CANCEL** to stop. On success you'll get a beep and buttons to **Open Folder** / **Play** the result.

CLI mode also supports the same options:

```bash
python media_stitcher.py --mode video --resolution 1080x1920 --output out.mp4 \
    --video-volume 50 --audio-volume 100 --fade-in 2 --fade-out 3
python media_stitcher.py --mode audio --no-loudnorm   # video loops to fill audio (default)
```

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
