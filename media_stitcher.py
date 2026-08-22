import os
import subprocess
import glob
import re
import shutil
import math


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
        length_mode="audio",
        target_resolution="1920x1080",
        progress_callback=None,
        video_volume=1.0,
        audio_volume=1.0,
        fade_in=2.0,
        fade_out=3.0,
        enable_loudnorm=True,
        auto_rename=True,
    ):
        self.audio_dir = audio_dir
        self.video_dir = video_dir
        self.output_file = output_file
        self.crossfade_duration = crossfade_duration
        self.crossfade_curve = crossfade_curve
        self.log_callback = log_callback
        self.ffmpeg_path = ffmpeg_path
        # Total-length control: "audio" = video loops to fill audio (default),
        # "video" = audio loops to fill video.
        if length_mode not in ("audio", "video"):
            raise ValueError(f"length_mode must be 'audio' or 'video', got: {length_mode}")
        self.length_mode = length_mode
        # Normalize "WxH" -> "W:H" (FFmpeg filter syntax)
        self.target_resolution = self.normalize_resolution(target_resolution)
        self.progress_callback = progress_callback
        # Mix volumes: linear gains in [0, 2] (0%..200%). 0 = muted.
        self.video_volume = max(0.0, min(2.0, float(video_volume)))
        self.audio_volume = max(0.0, min(2.0, float(audio_volume)))
        # Fades applied to the final mixed audio (0 disables that side)
        self.fade_in = max(0.0, float(fade_in))
        self.fade_out = max(0.0, float(fade_out))
        self.enable_loudnorm = bool(enable_loudnorm)
        self.auto_rename = bool(auto_rename)

        self.temp_audio = "temp_audio.wav"
        self.temp_video = "temp_video.mp4"
        self.temp_audio_loop = "temp_audio_loop.wav"
        self.temp_audio_loud = "temp_audio_loud.wav"
        self._audio_map_label = "[1:a]"
        self.stop_requested = False
        self.cancelled = False
        self._proc = None

    # ------------------------------------------------------------------ utils

    @staticmethod
    def normalize_resolution(res):
        return str(res).strip().lower().replace("x", ":")

    def log(self, message):
        print(message)
        if self.log_callback:
            self.log_callback(message)

    def emit_progress(self, percent, stage=""):
        if self.progress_callback:
            try:
                self.progress_callback(float(percent), stage)
            except Exception:
                pass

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

        # Also verify ffprobe availability (needed for duration probing)
        ffprobe = self.ffprobe_path
        if os.path.isabs(ffprobe):
            if not os.path.exists(ffprobe):
                self.log(f"Error: FFprobe not found at: {ffprobe}")
                raise Exception("FFprobe binary not found")
        else:
            if shutil.which(ffprobe) is None:
                self.log("Error: FFprobe is not installed or not in PATH.")
                raise Exception("FFprobe not found")

    @property
    def ffprobe_path(self):
        """Derive ffprobe path from the configured ffmpeg path."""
        if os.path.isabs(self.ffmpeg_path):
            directory = os.path.dirname(self.ffmpeg_path)
            if self.ffmpeg_path.lower().endswith("ffmpeg.exe"):
                return os.path.join(directory, "ffprobe.exe")
            if self.ffmpeg_path.lower().endswith("ffmpeg"):
                return os.path.join(directory, "ffprobe")
        return "ffprobe"

    def probe_duration(self, file_path):
        """Get media duration in seconds via ffprobe."""
        cmd = [
            self.ffprobe_path,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            file_path,
        ]
        out = subprocess.check_output(cmd, universal_newlines=True).strip()
        return float(out)

    def _has_audio_stream(self, file_path):
        """Return True if the file has at least one audio stream."""
        cmd = [
            self.ffprobe_path,
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=index",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            file_path,
        ]
        try:
            out = subprocess.check_output(cmd, universal_newlines=True).strip()
            return bool(out)
        except Exception:
            return False

    def get_files(self, directory, extensions):
        if not os.path.exists(directory):
            return []
        files = []
        for ext in extensions:
            files.extend(glob.glob(os.path.join(directory, f"*.{ext}")))
        return sorted(files, key=self.natural_sort_key)

    def cancel(self):
        """Request cancellation; kills the currently running ffmpeg process."""
        self.stop_requested = True
        if self._proc is not None:
            try:
                self._proc.kill()
            except Exception:
                pass

    def _check_cancel(self):
        if self.stop_requested:
            self.cancelled = True
            raise InterruptedError("Processing cancelled")

    def _run(self, args, target_duration=None, stage="", progress_offset=0.0, progress_span=0.0):
        """Run one ffmpeg command with progress parsing and cancellation support.

        args: ffmpeg arguments WITHOUT the binary name / global options.
        target_duration: expected output length in seconds (for progress %).
        stage: human-readable label forwarded to the progress callback.
        """
        self._check_cancel()

        cmd = [
            self.ffmpeg_path,
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostats",
            "-y",
            "-progress",
            "pipe:1",
            *args,
        ]

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
            encoding="utf-8",
            errors="replace",
        )
        self._proc = proc
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                line = line.strip()
                if self.stop_requested:
                    try:
                        proc.kill()
                    except Exception:
                        pass
                    self.cancelled = True
                    raise InterruptedError("Processing cancelled")
                if not line:
                    continue
                if line.startswith("out_time_us="):
                    # FFmpeg >= 5 emits out_time_us (microseconds); out_time_ms is
                    # ambiguous across builds (ms vs us), so we never trust it.
                    seconds = self._parse_progress_seconds(line, "out_time_us=", 1e-6)
                elif line.startswith("out_time="):
                    seconds = self._parse_progress_hms(line, "out_time=")
                else:
                    continue
                if seconds is not None and target_duration and target_duration > 0:
                    frac = min(seconds / target_duration, 1.0)
                    self.emit_progress(
                        progress_offset + progress_span * frac, stage
                    )
            proc.wait()
        finally:
            self._proc = None

        # A cancel may have killed the process; the pipe EOF can mask the flag,
        # so re-check after wait.
        if self.stop_requested:
            self.cancelled = True
            raise InterruptedError("Processing cancelled")

        stderr_tail = ""
        if proc.stderr:
            stderr_tail = proc.stderr.read().strip()
        if proc.returncode != 0:
            tail = "\n".join(stderr_tail.splitlines()[-5:])
            raise RuntimeError(
                f"FFmpeg failed (exit {proc.returncode})"
                + (f":\n{tail}" if tail else "")
            )

    @staticmethod
    def _parse_progress_seconds(line, prefix, multiplier):
        try:
            value = float(line.split("=", 1)[1])
            if value < 0:
                return None
            return value * multiplier
        except (ValueError, IndexError):
            return None

    @staticmethod
    def _parse_progress_hms(line, prefix):
        """Parse ffmpeg's out_time=HH:MM:SS.microseconds into seconds."""
        try:
            raw = line.split("=", 1)[1].strip()
            parts = raw.split(":")
            if len(parts) != 3:
                return None
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
        except (ValueError, IndexError):
            return None

    def _sum_durations(self, files):
        total = 0.0
        for f in files:
            try:
                total += self.probe_duration(f)
            except Exception:
                return None
        return total

    def scan_sources(self):
        """Return stats about the input folders, for preview in the GUI."""
        audio_files = self.get_files(self.audio_dir, ["mp3", "wav", "m4a", "flac"])
        video_files = self.get_files(self.video_dir, ["mp4", "mov", "avi", "mkv"])
        info = {
            "audio_count": len(audio_files),
            "video_count": len(video_files),
            "audio_total": self._sum_durations(audio_files) or 0.0,
            "video_total": self._sum_durations(video_files) or 0.0,
            "audio_files": audio_files,
            "video_files": video_files,
        }
        if len(audio_files) > 1 and info["audio_total"]:
            info["audio_total"] -= (len(audio_files) - 1) * self.crossfade_duration
        return info

    def _auto_rename(self, path):
        """If path exists, return 'name (2).ext' style alternative."""
        if not os.path.exists(path):
            return path
        base, ext = os.path.splitext(path)
        i = 2
        while os.path.exists(f"{base} ({i}){ext}"):
            i += 1
        new_path = f"{base} ({i}){ext}"
        self.log(f"Output file already exists — saving as: {new_path}")
        return new_path

    # ------------------------------------------------------------- stitch steps

    def _stitch_audio_step(self, files, target_duration=None, stage="", progress_offset=0.0, progress_span=0.0):
        if not files:
            return None
        if len(files) == 1:
            args = [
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
            self._run(
                args,
                target_duration=target_duration,
                stage=stage,
                progress_offset=progress_offset,
                progress_span=progress_span,
            )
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

            filter_complex += (
                f"{current_prev}{current_next}acrossfade=d={self.crossfade_duration}:"
                f"c1={self.crossfade_curve}:c2={self.crossfade_curve}[{out_label}];"
            )
            prev_label = out_label

        filter_complex = filter_complex.rstrip(";")

        args = [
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
        self._run(
            args,
            target_duration=target_duration,
            stage=stage,
            progress_offset=progress_offset,
            progress_span=progress_span,
        )
        return self.temp_audio

    def _stitch_video_step(self, files, target_duration=None, stage="", progress_offset=0.0, progress_span=0.0):
        if not files:
            return None

        inputs = []
        filter_parts = ""
        res = self.target_resolution

        # Keep the original audio tracks only if EVERY clip has one; otherwise a
        # concat with missing streams would fail, so we fall back to mute.
        keep_audio = all(self._has_audio_stream(f) for f in files)
        if not keep_audio:
            self.log(
                "Note: some video clips have no audio track — video sound is muted."
            )

        for i, f in enumerate(files):
            inputs.extend(["-i", f])
            filter_parts += (
                f"[{i}:v]scale={res}:force_original_aspect_ratio=decrease,"
                f"pad={res}:(ow-iw)/2:(oh-ih)/2,setsar=1[v{i}];"
            )
            if keep_audio:
                # Normalize sample rate / layout so the audio concat never fails
                filter_parts += (
                    f"[{i}:a]aresample=44100,"
                    f"aformat=sample_fmts=fltp:channel_layouts=stereo,"
                    f"asetpts=PTS-STARTPTS[va{i}];"
                )

        # concat consumes per-segment interleaved inputs: [v0][a0][v1][a1]...
        concat_inputs = ""
        for i in range(len(files)):
            concat_inputs += f"[v{i}]"
            if keep_audio:
                concat_inputs += f"[va{i}]"
        filter_parts += (
            f"{concat_inputs}concat=n={len(files)}:v=1:a={1 if keep_audio else 0}[outv]"
        )

        args = [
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
        self._run(
            args,
            target_duration=target_duration,
            stage=stage,
            progress_offset=progress_offset,
            progress_span=progress_span,
        )
        return self.temp_video

    def _black_video_step(self, stage="", progress_offset=0.0, progress_span=0.0):
        args = [
            "-f",
            "lavfi",
            "-i",
            f"color=c=black:s={self.target_resolution}:r=30",
            "-t",
            "1",
            self.temp_video,
        ]
        self._run(
            args,
            target_duration=1,
            stage=stage,
            progress_offset=progress_offset,
            progress_span=progress_span,
        )
        return self.temp_video

    # ------------------------------------------------------------- loop helpers

    def _build_audio_loop(self, target_duration, stage="", progress_offset=0.0, progress_span=0.0):
        """Create a seamlessly looped audio file (crossfaded seams) covering target_duration."""
        try:
            audio_dur = self.probe_duration(self.temp_audio)
        except Exception:
            self.log("Warning: could not probe audio duration; plain looping fallback.")
            return self.temp_audio

        if audio_dur <= 0:
            return self.temp_audio

        # Seam crossfade: short (50ms, at most 1/4 of the track)
        fade = min(0.05, audio_dur / 4.0)
        # n copies with (n-1) fades: total = n*audio_dur - (n-1)*fade  >=  target
        n = int(math.ceil((target_duration - fade) / max(audio_dur - fade, 0.001)))
        n = max(n, 1)

        if n <= 1:
            return self.temp_audio  # no looping needed
        if n > 50:
            self.log(
                f"Note: audio is much shorter than the video ({n} loops); "
                "using plain looping (seam clicks may occur)."
            )
            return self.temp_audio

        self.log(f"Looping audio {n}x with {fade * 1000:.0f}ms crossfade at seams")

        inputs = []
        for _ in range(n):
            inputs.extend(["-i", self.temp_audio])

        filter_complex = ""
        prev_label = "0"
        for i in range(1, n):
            out_label = f"al{i:02d}" if i < n - 1 else "outl"
            filter_complex += (
                f"[{prev_label}][{i}]acrossfade=d={fade}:"
                f"c1={self.crossfade_curve}:c2={self.crossfade_curve}[{out_label}];"
            )
            prev_label = out_label
        filter_complex = filter_complex.rstrip(";")

        args = [
            *inputs,
            "-filter_complex",
            filter_complex,
            "-map",
            f"[{prev_label}]",
            "-t",
            f"{target_duration:.3f}",
            "-acodec",
            "pcm_s16le",
            "-ar",
            "44100",
            "-ac",
            "2",
            self.temp_audio_loop,
        ]
        self._run(
            args,
            target_duration=target_duration,
            stage=stage,
            progress_offset=progress_offset,
            progress_span=progress_span,
        )
        return self.temp_audio_loop

    # ------------------------------------------------------------------- main

    def run(self):
        self.stop_requested = False
        self.cancelled = False

        # Stage weights (percent of the total progress bar)
        w_audio, w_video, w_loop, w_merge = 15.0, 50.0, 5.0, 30.0
        offset = 0.0

        try:
            self.check_ffmpeg()

            # Never silently overwrite an existing finished video (opt-out via auto_rename=False)
            if self.auto_rename:
                self.output_file = self._auto_rename(self.output_file)

            # Ensure dirs exist if running in CLI mode essentially, but class shouldn't auto create unless asked?
            # Let's just check files.
            audio_files = self.get_files(self.audio_dir, ["mp3", "wav", "m4a", "flac"])
            video_files = self.get_files(self.video_dir, ["mp4", "mov", "avi", "mkv"])

            if not audio_files:
                self.log(f"No audio files found in {self.audio_dir}!")
                return False

            # 1. Stitch Audio
            self.log("--- Step 1: Stitching Audio ---")
            audio_target = self._sum_durations(audio_files)
            if audio_target is not None and len(audio_files) > 1:
                audio_target -= (len(audio_files) - 1) * self.crossfade_duration
            self._stitch_audio_step(
                audio_files,
                target_duration=audio_target,
                stage="Stitching audio",
                progress_offset=offset,
                progress_span=w_audio,
            )
            offset += w_audio

            # 1b. Loudness normalization (optional) — evens out volume between songs
            if self.enable_loudnorm:
                self._check_cancel()
                self.log("Normalizing loudness (EBU R128, -16 LUFS)...")
                self._run(
                    [
                        "-i",
                        self.temp_audio,
                        "-af",
                        "loudnorm=I=-16:TP=-1.5:LRA=11",
                        "-ar",
                        "44100",
                        "-ac",
                        "2",
                        self.temp_audio_loud,
                    ],
                    target_duration=audio_target,
                    stage="Normalizing loudness",
                    progress_offset=offset - w_audio,
                    progress_span=w_audio,
                )
                os.replace(self.temp_audio_loud, self.temp_audio)

            # 2. Stitch Video
            if video_files:
                self.log("--- Step 2: Stitching Video ---")
                video_target = self._sum_durations(video_files)
                self._stitch_video_step(
                    video_files,
                    target_duration=video_target,
                    stage="Stitching video",
                    progress_offset=offset,
                    progress_span=w_video,
                )
            else:
                self.log("No video files found. Creating black background.")
                self._black_video_step(
                    stage="Creating background",
                    progress_offset=offset,
                    progress_span=w_video,
                )
            offset += w_video

            # 3. Probe the stitched intermediates to learn the total length
            try:
                audio_dur = self.probe_duration(self.temp_audio)
                video_dur = self.probe_duration(self.temp_video)
            except Exception as e:
                self.log(
                    f"Warning: could not probe durations ({e}); falling back to -shortest."
                )
                audio_dur = None
                video_dur = None

            # 4. Build the looped track (only when the other track must be filled)
            total = None
            loop_audio_file = self.temp_audio
            merge_span = w_merge

            if self.length_mode == "video":
                if video_dur is not None:
                    total = video_dur
                    if audio_dur is not None and audio_dur < video_dur:
                        self._check_cancel()
                        self.log("--- Building seamlessly looped audio ---")
                        loop_audio_file = self._build_audio_loop(
                            video_dur,
                            stage="Looping audio",
                            progress_offset=offset,
                            progress_span=w_loop,
                        )
                        offset += w_loop
                    else:
                        merge_span += w_loop
            else:  # length_mode == "audio" (default)
                if audio_dur is not None:
                    total = audio_dur
                merge_span += w_loop

            # 5. Final Merge
            self._check_cancel()
            self.log("--- Step 3: Merging & Looping ---")

            # Build the audio filter graph: mix the video soundtrack (if any) with
            # the music at chosen volumes, then fade the final result in/out.
            video_has_audio = self._has_audio_stream(self.temp_video)
            fade_in = fade_out = 0.0
            if total is not None and total > 0:
                fade_in = min(self.fade_in, total / 2.0)
                fade_out = min(self.fade_out, total / 2.0)

            need_filter = (
                video_has_audio
                or self.audio_volume != 1.0
                or fade_in > 0
                or fade_out > 0
            )
            filter_complex = None
            if need_filter:
                if video_has_audio:
                    self.log(
                        f"Mixing: video sound {self.video_volume * 100:.0f}%, "
                        f"music {self.audio_volume * 100:.0f}%"
                    )
                parts = [f"[1:a]volume={self.audio_volume:.3f}[ma]"]
                final_label = "[ma]"
                if video_has_audio:
                    parts.append(f"[0:a]volume={self.video_volume:.3f}[va]")
                    parts.append(
                        "[va][ma]amix=inputs=2:duration=first:"
                        "dropout_transition=0:normalize=0[mix]"
                    )
                    final_label = "[mix]"
                fades = []
                if fade_in > 0:
                    fades.append(f"afade=t=in:st=0:d={fade_in:.3f}")
                if fade_out > 0:
                    fades.append(
                        f"afade=t=out:st={total - fade_out:.3f}:d={fade_out:.3f}"
                    )
                if fades:
                    parts.append(f"{final_label}{','.join(fades)}[aout]")
                    final_label = "[aout]"
                    self.log(
                        f"Fades: in {fade_in:.1f}s, out {fade_out:.1f}s"
                    )
                filter_complex = ";".join(parts)
                self._audio_map_label = final_label

            if self.length_mode == "video":
                self.log(
                    f"Length mode: video ({total:.2f}s) — looping audio"
                    if total is not None
                    else "Length mode: video — looping audio"
                )
                args = [
                    "-i",
                    self.temp_video,
                    "-i",
                    loop_audio_file,
                ]
                if filter_complex is not None:
                    args += [
                        "-filter_complex",
                        filter_complex,
                        "-map",
                        "0:v",
                        "-map",
                        self._audio_map_label,
                    ]
                else:
                    args += ["-map", "0:v", "-map", "1:a"]
                args += ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k"]
                if total is not None:
                    args += ["-t", f"{total:.3f}"]
                else:
                    args += ["-shortest"]
                args.append(self.output_file)
            else:
                self.log(
                    f"Length mode: audio ({total:.2f}s) — looping video"
                    if total is not None
                    else "Length mode: audio — looping video"
                )
                args = [
                    "-stream_loop",
                    "-1",
                    "-i",
                    self.temp_video,
                    "-i",
                    self.temp_audio,
                ]
                if filter_complex is not None:
                    args += [
                        "-filter_complex",
                        filter_complex,
                        "-map",
                        "0:v",
                        "-map",
                        self._audio_map_label,
                    ]
                else:
                    args += ["-map", "0:v", "-map", "1:a"]
                args += ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k"]
                if total is not None:
                    args += ["-t", f"{total:.3f}"]
                else:
                    args += ["-shortest"]
                args.append(self.output_file)

            self._run(
                args,
                target_duration=total,
                stage="Merging",
                progress_offset=offset,
                progress_span=merge_span,
            )

            self.log(f"Done! Saved to: {os.path.abspath(self.output_file)}")

            # Cleanup on success
            self._cleanup()
            return True

        except InterruptedError as e:
            self.log(f"Cancelled: {e}")
            self.cancelled = True
            self._cleanup()
            return False
        except Exception as e:
            self.log(f"An error occurred: {str(e)}")
            return False

    def _cleanup(self):
        for path in (
            self.temp_audio,
            self.temp_video,
            self.temp_audio_loop,
            self.temp_audio_loud,
        ):
            if os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass


# CLI Wrapper for backward compatibility
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="VidCut - auto media stitcher (CLI)")
    parser.add_argument("--audio-dir", default="audio", help="Folder with audio files")
    parser.add_argument("--video-dir", default="video", help="Folder with video files")
    parser.add_argument("--output", default="final_output.mp4", help="Output file path")
    parser.add_argument("--crossfade", type=float, default=3.0, help="Crossfade duration (s)")
    parser.add_argument("--curve", default="tri", help="Crossfade curve (e.g. tri, qsin)")
    parser.add_argument(
        "--mode",
        choices=["audio", "video"],
        default="audio",
        help="Total-length control: 'audio' = loop video to fill audio (default); "
        "'video' = loop audio to fill video",
    )
    parser.add_argument(
        "--resolution",
        default="1920x1080",
        help="Output resolution, e.g. 1920x1080 or 1080x1920",
    )
    parser.add_argument(
        "--video-volume",
        type=int,
        default=100,
        help="Volume of the video clips' own soundtracks, in percent (0-200)",
    )
    parser.add_argument(
        "--audio-volume",
        type=int,
        default=100,
        help="Volume of the music track, in percent (0-200)",
    )
    parser.add_argument(
        "--fade-in",
        type=float,
        default=2.0,
        help="Fade-in at the start of the final audio, in seconds (0 disables)",
    )
    parser.add_argument(
        "--fade-out",
        type=float,
        default=3.0,
        help="Fade-out at the end of the final audio, in seconds (0 disables)",
    )
    parser.add_argument(
        "--no-loudnorm",
        action="store_true",
        help="Disable loudness normalization of the music track",
    )
    parser.add_argument(
        "--no-rename",
        action="store_true",
        help="Overwrite an existing output file instead of auto-renaming",
    )
    args = parser.parse_args()

    # Create dirs if not exist
    for d in [args.audio_dir, args.video_dir]:
        if not os.path.exists(d):
            os.makedirs(d)
            print(f"Created directory: {d}")

    stitcher = MediaStitcher(
        args.audio_dir,
        args.video_dir,
        args.output,
        args.crossfade,
        args.curve,
        length_mode=args.mode,
        target_resolution=args.resolution,
        video_volume=args.video_volume / 100.0,
        audio_volume=args.audio_volume / 100.0,
        fade_in=args.fade_in,
        fade_out=args.fade_out,
        enable_loudnorm=not args.no_loudnorm,
        auto_rename=not args.no_rename,
    )
    stitcher.run()
