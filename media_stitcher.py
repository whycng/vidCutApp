import os
import subprocess
import glob
import re
import sys
import shutil


class MediaStitcher:
    def __init__(
        self,
        audio_dir="audio",
        video_dir="video",
        output_file="final_output.mp4",
        crossfade_duration=3,
        crossfade_curve="tri",
        log_callback=None,
        ffmpeg_path="ffmpeg",
    ):
        self.audio_dir = audio_dir
        self.video_dir = video_dir
        self.output_file = output_file
        self.crossfade_duration = crossfade_duration
        self.crossfade_curve = crossfade_curve
        self.log_callback = log_callback
        self.ffmpeg_path = ffmpeg_path

        self.temp_audio = "temp_audio.wav"
        self.temp_video = "temp_video.mp4"
        self.target_resolution = "1920:1080"
        self.stop_requested = False

    def log(self, message):
        print(message)
        if self.log_callback:
            self.log_callback(message)

    def natural_sort_key(self, s):
        """Sorts strings containing numbers naturally."""
        return [
            int(text) if text.isdigit() else text.lower()
            for text in re.split("([0-9]+)", s)
        ]

    def check_ffmpeg(self):
        # If full path provided, check file existence
        if os.path.isabs(self.ffmpeg_path):
            if not os.path.exists(self.ffmpeg_path):
                self.log(
                    f"Error: FFmpeg not found at provided path: {self.ffmpeg_path}"
                )
                raise Exception("FFmpeg binary not found")
        else:
            # Check PATH
            if shutil.which(self.ffmpeg_path) is None:
                self.log("Error: FFmpeg is not installed or not in PATH.")
                raise Exception("FFmpeg not found")

    def get_files(self, directory, extensions):
        if not os.path.exists(directory):
            return []
        files = []
        for ext in extensions:
            files.extend(glob.glob(os.path.join(directory, f"*.{ext}")))
        return sorted(files, key=self.natural_sort_key)

    def stitch_audio(self, files):
        if not files:
            return None

        self.log(f"Stitching {len(files)} audio files...")

        if len(files) == 1:
            cmd = [
                self.ffmpeg_path,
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
                self.temp_audio,
            ]
            subprocess.run(cmd, check=True)
            return self.temp_audio

        filter_complex = ""
        inputs = []
        for f in files:
            inputs.extend(["-i", f])

        prev_label = "0"
        for i in range(1, len(files)):
            next_input = f"{i}"
            current_prev = f"[{prev_label}]" if i > 1 else "[0]"
            current_next = f"[{next_input}]"
            out_label = f"a{i:02d}" if i < len(files) - 1 else "outa"

            filter_complex += f"{current_prev}{current_next}acrossfade=d={self.crossfade_duration}:c1={self.crossfade_curve}:c2={self.crossfade_curve}[{out_label}];"
            prev_label = out_label

        filter_complex = filter_complex.rstrip(";")

        cmd = [
            self.ffmpeg_path,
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
            self.temp_audio,
        ]

        self.log("Running audio stitch command...")
        # Capture stderr to avoid spamming console unless error, or redirect to log?
        # For simplicity, let it print to stdout which might be captured by GUI if we wanted,
        # but we are using log_callback for high level info.
        subprocess.run(cmd, check=True)
        return self.temp_audio

    def stitch_video(self, files):
        if not files:
            return None

        self.log(f"Stitching {len(files)} video files...")

        inputs = []
        filter_parts = ""

        for i, f in enumerate(files):
            inputs.extend(["-i", f])
            filter_parts += f"[{i}:v]scale={self.target_resolution}:force_original_aspect_ratio=decrease,pad={self.target_resolution}:(ow-iw)/2:(oh-ih)/2,setsar=1[v{i}];"

        concat_inputs = "".join([f"[v{i}]" for i in range(len(files))])
        filter_parts += f"{concat_inputs}concat=n={len(files)}:v=1:a=0[outv]"

        cmd = [
            self.ffmpeg_path,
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
            "yuv420p",
            self.temp_video,
        ]

        self.log("Running video stitch command...")
        subprocess.run(cmd, check=True)
        return self.temp_video

    def run(self):
        try:
            self.check_ffmpeg()

            # Ensure dirs exist if running in CLI mode essentially, but class shouldn't auto create unless asked?
            # Let's just check files.
            audio_files = self.get_files(self.audio_dir, ["mp3", "wav", "m4a", "flac"])
            video_files = self.get_files(self.video_dir, ["mp4", "mov", "avi", "mkv"])

            if not audio_files:
                self.log(f"No audio files found in {self.audio_dir}!")
                return False

            # 1. Stitch Audio
            self.log("--- Step 1: Stitching Audio ---")
            self.stitch_audio(audio_files)

            # 2. Stitch Video
            if video_files:
                self.log("--- Step 2: Stitching Video ---")
                self.stitch_video(video_files)
            else:
                self.log("No video files found. Creating black background.")
                cmd = [
                    self.ffmpeg_path,
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    f"color=c=black:s={self.target_resolution}:r=30",
                    "-t",
                    "1",
                    self.temp_video,
                ]
                subprocess.run(cmd, check=True)

            # 3. Final Merge
            self.log("--- Step 3: Merging & Looping ---")
            cmd = [
                self.ffmpeg_path,
                "-y",
                "-stream_loop",
                "-1",
                "-i",
                self.temp_video,
                "-i",
                self.temp_audio,
                "-map",
                "0:v",
                "-map",
                "1:a",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-shortest",
                self.output_file,
            ]
            subprocess.run(cmd, check=True)

            self.log(f"Done! Saved to: {os.path.abspath(self.output_file)}")

            # Cleanup
            if os.path.exists(self.temp_audio):
                os.remove(self.temp_audio)
            if os.path.exists(self.temp_video):
                os.remove(self.temp_video)
            return True

        except Exception as e:
            self.log(f"An error occurred: {str(e)}")
            return False


# CLI Wrapper for backward compatibility
if __name__ == "__main__":
    # Default Config
    AUDIO_DIR = "audio"
    VIDEO_DIR = "video"
    OUTPUT_FILE = "final_output.mp4"
    CROSSFADE_DURATION = 3
    CROSSFADE_CURVE = "tri"

    # Create dirs if not exist
    for d in [AUDIO_DIR, VIDEO_DIR]:
        if not os.path.exists(d):
            os.makedirs(d)
            print(f"Created directory: {d}")

    stitcher = MediaStitcher(
        AUDIO_DIR, VIDEO_DIR, OUTPUT_FILE, CROSSFADE_DURATION, CROSSFADE_CURVE
    )
    stitcher.run()
