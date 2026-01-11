import os
import subprocess
import glob
import re
import sys
import shutil

# Configuration
AUDIO_DIR = "audio"
VIDEO_DIR = "video"
OUTPUT_FILE = "final_output.mp4"
TEMP_AUDIO = "temp_audio.wav"
TEMP_VIDEO = "temp_video.mp4"
TARGET_RESOLUTION = "1920:1080"

# --- Audio Stitching Configuration ---
# Crossfade Duration: The time (in seconds) where two songs overlap.
# Song A fades OUT during this time, while Song B fades IN.
CROSSFADE_DURATION = 3

# Crossfade Curve: 'tri' (triangular), 'qsine', 'esine', 'log', 'lin' (linear)
# 'tri' is usually smooth for music.
CROSSFADE_CURVE = "tri"
# -------------------------------------


def natural_sort_key(s):
    """Sorts strings containing numbers naturally (1, 2, 10 instead of 1, 10, 2)."""
    return [
        int(text) if text.isdigit() else text.lower()
        for text in re.split("([0-9]+)", s)
    ]


def check_ffmpeg():
    if shutil.which("ffmpeg") is None:
        print("Error: FFmpeg is not installed or not in PATH.")
        sys.exit(1)
    if shutil.which("ffprobe") is None:
        print("Warning: ffprobe not found, some checks might fail.")


def ensure_dirs():
    for d in [AUDIO_DIR, VIDEO_DIR]:
        if not os.path.exists(d):
            os.makedirs(d)
            print(f"Created directory: {d}")

    # Check if directories are empty
    audio_files = get_files(AUDIO_DIR, ["mp3", "wav", "m4a", "flac"])
    video_files = get_files(VIDEO_DIR, ["mp4", "mov", "avi", "mkv"])

    if not audio_files and not video_files:
        print(
            f"Please put audio files in './{AUDIO_DIR}' and video files in './{VIDEO_DIR}' and run again."
        )
        sys.exit(0)
    return audio_files, video_files


def get_files(directory, extensions):
    files = []
    for ext in extensions:
        files.extend(glob.glob(os.path.join(directory, f"*.{ext}")))
    return sorted(files, key=natural_sort_key)


def stitch_audio(files):
    if not files:
        print("No audio files found. Generating silent audio?")
        return None  # Handle case if needed, generally we expect audio

    print(f"Stitching {len(files)} audio files...")

    if len(files) == 1:
        # Just copy or convert to consistent format
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            files[0],
            "-vn",
            "-acodec",
            "pcm_s16le",
            "-ar",
            "44100",
            "-ac",
            "2",
            TEMP_AUDIO,
        ]
        subprocess.run(cmd, check=True)
        return TEMP_AUDIO

    # Build complex filter for crossfade
    # [0][1]acrossfade=d=3:c1=tri:c2=tri[a01];[a01][2]acrossfade...

    filter_complex = ""
    inputs = []

    # -i input1 -i input2 ...
    for f in files:
        inputs.extend(["-i", f])

    # Construct filter chain
    # e.g. 3 files:
    # [0][1]acrossfade=d=X[a1];[a1][2]acrossfade=d=X[out]

    # Labels
    prev_label = "0"

    for i in range(1, len(files)):
        next_input = f"{i}"
        # If it's the first iteration, prev_label is input 0.
        # If subsequent, prev_label is the output of previous filter (e.g. a01)

        current_prev = f"[{prev_label}]" if i > 1 else "[0]"
        current_next = f"[{next_input}]"
        out_label = f"a{i:02d}" if i < len(files) - 1 else "outa"

        filter_complex += f"{current_prev}{current_next}acrossfade=d={CROSSFADE_DURATION}:c1={CROSSFADE_CURVE}:c2={CROSSFADE_CURVE}[{out_label}];"
        prev_label = out_label

    # Remove trailing semicolon
    filter_complex = filter_complex.rstrip(";")

    cmd = [
        "ffmpeg",
        "-y",
        *inputs,
        "-filter_complex",
        filter_complex,
        "-map",
        f"[{prev_label}]",
        "-vn",
        "-acodec",
        "pcm_s16le",
        "-ar",
        "44100",
        "-ac",
        "2",
        TEMP_AUDIO,
    ]

    print("Running audio stitch...")
    subprocess.run(cmd, check=True)
    return TEMP_AUDIO


def stitch_video(files):
    if not files:
        return None

    print(f"Stitching {len(files)} video files...")

    # We must normalize videos to same resolution/framerate to concatenate safely via filter
    # Using filter_complex concat

    inputs = []
    filter_parts = ""

    for i, f in enumerate(files):
        inputs.extend(["-i", f])
        # Scale and Pad to 1920x1080, set SAR to 1
        # setsar=1 prevents aspect ratio issues
        filter_parts += f"[{i}:v]scale={TARGET_RESOLUTION}:force_original_aspect_ratio=decrease,pad={TARGET_RESOLUTION}:(ow-iw)/2:(oh-ih)/2,setsar=1[v{i}];"

    # Concat
    # [v0][v1]...concat=n=N:v=1:a=0[outv]
    concat_inputs = "".join([f"[v{i}]" for i in range(len(files))])
    filter_parts += f"{concat_inputs}concat=n={len(files)}:v=1:a=0[outv]"

    cmd = [
        "ffmpeg",
        "-y",
        *inputs,
        "-filter_complex",
        filter_parts,
        "-map",
        "[outv]",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "23",
        "-pix_fmt",
        "yuv420p",  # Ensure compatibility
        TEMP_VIDEO,
    ]

    print("Running video stitch...")
    subprocess.run(cmd, check=True)
    return TEMP_VIDEO


def main():
    check_ffmpeg()
    audio_files, video_files = ensure_dirs()

    if not audio_files:
        print("No audio files found!")
        return

    # 1. Stitch Audio
    print("--- Step 1: Stitching Audio ---")
    stitch_audio(audio_files)

    if not os.path.exists(TEMP_AUDIO):
        print("Audio stitching failed.")
        sys.exit(1)

    # 2. Stitch Video
    if video_files:
        print("--- Step 2: Stitching Video ---")
        stitch_video(video_files)
    else:
        print("No video files found. Creating black background?")
        # Creating a simple black video of 1 sec to loop?
        # For now, let's assume user provides video or we fail/warn.
        # Let's generate a black frame if no video
        cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c=black:s={TARGET_RESOLUTION}:r=30",
            "-t",
            "1",
            TEMP_VIDEO,
        ]
        subprocess.run(cmd)

    # 3. Final Merge (Loop video to match audio)
    print("--- Step 3: Merging & Looping ---")

    # Command: Loop video input, take audio input, cut to shortest (which should be audio length if video checks out,
    # but strictly we want to Cut to Audio Length. 'shortest' does that if Video is infinite loop)
    # -stream_loop -1 must be before input video

    cmd = [
        "ffmpeg",
        "-y",
        "-stream_loop",
        "-1",
        "-i",
        TEMP_VIDEO,
        "-i",
        TEMP_AUDIO,
        "-map",
        "0:v",
        "-map",
        "1:a",
        "-c:v",
        "copy",  # We re-encoded video in step 2, so copy is fast
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-shortest",
        OUTPUT_FILE,
    ]

    print(f"Executing: {' '.join(cmd)}")
    subprocess.run(cmd, check=True)

    print(f"\nDone! Output saved to: {os.path.abspath(OUTPUT_FILE)}")

    # Cleanup
    if os.path.exists(TEMP_AUDIO):
        os.remove(TEMP_AUDIO)
    if os.path.exists(TEMP_VIDEO):
        os.remove(TEMP_VIDEO)


if __name__ == "__main__":
    main()
