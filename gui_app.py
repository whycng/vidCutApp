import sys
import os
import shutil
from PyQt6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QLineEdit,
    QFileDialog,
    QGroupBox,
    QFormLayout,
    QSpinBox,
    QDoubleSpinBox,
    QComboBox,
    QTextEdit,
    QMessageBox,
    QProgressBar,
    QCheckBox,
)
from PyQt6.QtCore import QThread, pyqtSignal, Qt, QSettings, QUrl
from PyQt6.QtGui import QDragEnterEvent, QDropEvent, QDesktopServices
from media_stitcher import MediaStitcher
import qdarktheme

# Translation Dictionary
TRANSLATIONS = {
    "en": {
        "title": "VidCut Auto Stitcher",
        "grp_dir": "Directories",
        "audio_dir": "Audio Folder:",
        "video_dir": "Video Folder:",
        "ffmpeg_dir": "FFmpeg Path:",
        "browse": "Browse",
        "grp_settings": "Settings",
        "fade_time": "Crossfade Time:",
        "fade_curve": "Fade Curve:",
        "length_mode": "Length Control:",
        "mode_audio": "Audio length (video loops)",
        "mode_video": "Video length (audio loops)",
        "start": "START PROCESSING",
        "processing": "Processing...",
        "cancel": "CANCEL",
        "done": "Done",
        "done_msg": "Processing Complete Successfully!",
        "error": "Error",
        "error_msg": "Processing Failed. Check logs.",
        "cancelled": "Cancelled",
        "cancelled_msg": "Processing was cancelled.",
        "grp_output": "Output Settings",
        "output_file": "Output File:",
        "resolution": "Resolution:",
        "custom_res": "Custom...",
        "video_volume": "Video Sound:",
        "audio_volume": "Music Volume:",
        "chk_fade": "Fade in/out the final audio",
        "chk_loudnorm": "Loudness equalize (unify volume)",
        "scan": "Scan Sources",
        "scanning": "Scanning...",
        "preview_audio": "Audio: {n} file(s) \u00b7 {dur}",
        "preview_video": "Video: {n} file(s) \u00b7 {dur}",
        "preview_hint": "Click Scan to preview sources",
        "open_folder": "Open Folder",
        "play": "Play",
        "lang_switch": "中文",
        "select_dir": "Select Directory",
        "select_file": "Select File",
        "select_save": "Save Output As",
    },
    "zh": {
        "title": "VidCut 自动拼接工具",
        "grp_dir": "素材目录",
        "audio_dir": "音频文件夹:",
        "video_dir": "视频文件夹:",
        "ffmpeg_dir": "FFmpeg 路径:",
        "browse": "浏览",
        "grp_settings": "参数设置",
        "fade_time": "混音时长 (秒):",
        "fade_curve": "渐变曲线:",
        "length_mode": "总时长控制:",
        "mode_audio": "以音频长度为准（视频循环）",
        "mode_video": "以视频长度为准（音频循环）",
        "start": "开始处理",
        "processing": "处理中...",
        "cancel": "取消",
        "done": "完成",
        "done_msg": "处理成功完成！",
        "error": "错误",
        "error_msg": "处理失败，请查看日志。",
        "cancelled": "已取消",
        "cancelled_msg": "处理已被取消。",
        "grp_output": "输出设置",
        "output_file": "输出文件:",
        "resolution": "分辨率:",
        "custom_res": "自定义...",
        "video_volume": "视频原声音量:",
        "audio_volume": "音乐音量:",
        "chk_fade": "成品首尾淡入淡出",
        "chk_loudnorm": "响度均衡（统一音量）",
        "scan": "扫描素材",
        "scanning": "扫描中...",
        "preview_audio": "音频: {n} 个文件 \u00b7 {dur}",
        "preview_video": "视频: {n} 个文件 \u00b7 {dur}",
        "preview_hint": "点击\u201c扫描素材\u201d查看素材",
        "open_folder": "打开文件夹",
        "play": "播放",
        "lang_switch": "English",
        "select_dir": "选择文件夹",
        "select_file": "选择文件",
        "select_save": "保存输出为",
    },
}


class DragDropLineEdit(QLineEdit):
    def __init__(self, parent=None, is_file=False):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.is_file = is_file

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.accept()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent):
        if event.mimeData().hasUrls():
            url = event.mimeData().urls()[0]
            path = url.toLocalFile()
            if self.is_file and os.path.isfile(path):
                self.setText(path)
            elif not self.is_file and os.path.isdir(path):
                self.setText(path)
            # Relaxed rule: if user drags file to folder input, take parent dir?
            # Nah, let's keep it strict or user might interpret wrong.
            elif not self.is_file and os.path.isfile(path):
                # If Drag file to folder input, set to dirname
                self.setText(os.path.dirname(path))


class Worker(QThread):
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(bool)
    progress_signal = pyqtSignal(float, str)
    cancelled_signal = pyqtSignal()

    def __init__(self, stitcher):
        super().__init__()
        self.stitcher = stitcher
        # hook up the callbacks
        self.stitcher.log_callback = self.emit_log
        self.stitcher.progress_callback = self.emit_progress

    def emit_log(self, message):
        self.log_signal.emit(message)

    def emit_progress(self, percent, stage):
        self.progress_signal.emit(percent, stage)

    def cancel(self):
        self.stitcher.cancel()

    def run(self):
        success = self.stitcher.run()
        if success:
            self.finished_signal.emit(True)
        elif self.stitcher.cancelled:
            self.cancelled_signal.emit()
        else:
            self.finished_signal.emit(False)


class MainWindow(QMainWindow):
    # (label, (width, height)); (0, 0) means "custom"
    RES_PRESETS = [
        ("1920x1080 (16:9)", (1920, 1080)),
        ("1280x720 (16:9)", (1280, 720)),
        ("1080x1920 (9:16)", (1080, 1920)),
        ("3840x2160 (4K)", (3840, 2160)),
    ]

    def __init__(self):
        super().__init__()
        self.current_lang = "en"
        self.setWindowTitle("VidCut - Media Stitcher")
        self.resize(700, 780)

        # Central Widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)
        layout.setSpacing(15)

        # --- Top Bar (Title + Lang Switch) ---
        top_bar = QHBoxLayout()

        self.header = QLabel()
        self.header.setStyleSheet("font-size: 24px; font-weight: bold; color: #4CAF50;")
        self.header.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.btn_lang = QPushButton()
        self.btn_lang.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_lang.setFixedWidth(80)
        self.btn_lang.clicked.connect(self.toggle_language)

        top_bar.addWidget(self.header)
        top_bar.addWidget(self.btn_lang)

        layout.addLayout(top_bar)

        # --- Directories Group ---
        self.dir_group = QGroupBox()
        dir_layout = QFormLayout()

        # Audio
        self.audio_input = DragDropLineEdit(os.path.abspath("audio"))
        self.btn_audio = QPushButton()
        self.btn_audio.clicked.connect(lambda: self.browse_dir(self.audio_input))

        audio_row = QHBoxLayout()
        audio_row.addWidget(self.audio_input)
        audio_row.addWidget(self.btn_audio)

        self.lbl_audio = QLabel()
        dir_layout.addRow(self.lbl_audio, audio_row)

        # Video
        self.video_input = DragDropLineEdit(os.path.abspath("video"))
        self.btn_video = QPushButton()
        self.btn_video.clicked.connect(lambda: self.browse_dir(self.video_input))

        video_row = QHBoxLayout()
        video_row.addWidget(self.video_input)
        video_row.addWidget(self.btn_video)

        self.lbl_video = QLabel()
        dir_layout.addRow(self.lbl_video, video_row)

        # FFmpeg
        default_ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
        self.ffmpeg_input = DragDropLineEdit(default_ffmpeg, is_file=True)
        self.btn_ffmpeg = QPushButton()
        self.btn_ffmpeg.clicked.connect(lambda: self.browse_file(self.ffmpeg_input))

        ffmpeg_row = QHBoxLayout()
        ffmpeg_row.addWidget(self.ffmpeg_input)
        ffmpeg_row.addWidget(self.btn_ffmpeg)

        self.lbl_ffmpeg = QLabel()
        dir_layout.addRow(self.lbl_ffmpeg, ffmpeg_row)

        self.dir_group.setLayout(dir_layout)
        layout.addWidget(self.dir_group)

        # --- Source preview (file counts / total durations) ---
        preview_row = QHBoxLayout()
        self.lbl_preview = QLabel()
        self.lbl_preview.setWordWrap(True)
        self.btn_scan = QPushButton()
        self.btn_scan.clicked.connect(self.scan_sources)
        preview_row.addWidget(self.lbl_preview, 1)
        preview_row.addWidget(self.btn_scan, 0)
        layout.addLayout(preview_row)

        # --- Settings Group ---
        self.settings_group = QGroupBox()
        settings_layout = QHBoxLayout()

        self.spin_fade = QSpinBox()
        self.spin_fade.setRange(0, 10)
        self.spin_fade.setValue(3)
        self.spin_fade.setSuffix(" s")

        self.combo_curve = QComboBox()
        # FFmpeg accepted curves: tri, qsin, esin, hsin, log, par, qua, cub, squ, cbzr, gaus, sinc, lanc, blk
        self.combo_curve.addItems(["tri", "qsin", "esin", "log", "hsin"])

        form_l = QFormLayout()
        self.lbl_fade = QLabel()
        form_l.addRow(self.lbl_fade, self.spin_fade)
        settings_layout.addLayout(form_l)

        form_r = QFormLayout()
        self.lbl_curve = QLabel()
        form_r.addRow(self.lbl_curve, self.combo_curve)
        settings_layout.addLayout(form_r)

        # Length-control mode selector (initial items so restore/index logic works)
        self.combo_mode = QComboBox()
        self.combo_mode.setMinimumWidth(220)
        self.combo_mode.addItems(
            ["Audio length (video loops)", "Video length (audio loops)"]
        )

        form_c = QFormLayout()
        self.lbl_mode = QLabel()
        form_c.addRow(self.lbl_mode, self.combo_mode)
        settings_layout.addLayout(form_c)

        self.settings_group.setLayout(settings_layout)
        layout.addWidget(self.settings_group)

        # --- Output Settings Group ---
        self.output_group = QGroupBox()
        out_layout = QFormLayout()

        self.output_input = DragDropLineEdit(os.path.abspath("final_output.mp4"), is_file=True)
        self.btn_output = QPushButton()
        self.btn_output.clicked.connect(self.browse_save)

        output_row = QHBoxLayout()
        output_row.addWidget(self.output_input)
        output_row.addWidget(self.btn_output)

        self.lbl_output = QLabel()
        out_layout.addRow(self.lbl_output, output_row)

        self.combo_res = QComboBox()
        for label, data in self.RES_PRESETS:
            self.combo_res.addItem(label, data)
        self.combo_res.addItem("Custom...", (0, 0))
        self.combo_res.currentIndexChanged.connect(self.on_res_changed)

        self.spin_w = QSpinBox()
        self.spin_w.setRange(16, 7680)
        self.spin_w.setValue(1920)
        self.spin_w.setSuffix(" px")
        self.spin_h = QSpinBox()
        self.spin_h.setRange(16, 7680)
        self.spin_h.setValue(1080)
        self.spin_h.setSuffix(" px")

        self.lbl_x = QLabel("x")

        res_row = QHBoxLayout()
        res_row.addWidget(self.combo_res)
        res_row.addWidget(self.spin_w)
        res_row.addWidget(self.lbl_x)
        res_row.addWidget(self.spin_h)

        self.lbl_res = QLabel()
        out_layout.addRow(self.lbl_res, res_row)

        # Volume controls (percent of the original; 0 = mute)
        self.spin_video_vol = QDoubleSpinBox()
        self.spin_video_vol.setRange(0, 200)
        self.spin_video_vol.setValue(100)
        self.spin_video_vol.setSuffix(" %")
        self.spin_video_vol.setSingleStep(5)
        self.lbl_video_vol = QLabel()
        out_layout.addRow(self.lbl_video_vol, self.spin_video_vol)

        self.spin_audio_vol = QDoubleSpinBox()
        self.spin_audio_vol.setRange(0, 200)
        self.spin_audio_vol.setValue(100)
        self.spin_audio_vol.setSuffix(" %")
        self.spin_audio_vol.setSingleStep(5)
        self.lbl_audio_vol = QLabel()
        out_layout.addRow(self.lbl_audio_vol, self.spin_audio_vol)

        self.chk_fade = QCheckBox()
        self.chk_fade.setChecked(True)
        out_layout.addRow(self.chk_fade)

        self.chk_loudnorm = QCheckBox()
        self.chk_loudnorm.setChecked(True)
        out_layout.addRow(self.chk_loudnorm)

        self.output_group.setLayout(out_layout)
        layout.addWidget(self.output_group)

        # --- Progress ---
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_bar)

        self.status_label = QLabel()
        layout.addWidget(self.status_label)

        # --- Action ---
        self.btn_run = QPushButton()
        self.btn_run.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_run.setFixedHeight(50)
        # Define base style
        self.btn_style = """
            QPushButton {
                background-color: #4CAF50; 
                color: white; 
                font-size: 16px; 
                font-weight: bold;
                border-radius: 5px;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
            QPushButton:disabled {
                background-color: #555;
            }
        """
        self.btn_run.setStyleSheet(self.btn_style)
        self.btn_run.clicked.connect(self.start_processing)

        self.btn_cancel = QPushButton()
        self.btn_cancel.setFixedHeight(50)
        self.btn_cancel.setFixedWidth(130)
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self.cancel_processing)

        btn_row = QHBoxLayout()
        btn_row.addWidget(self.btn_run, 1)
        btn_row.addWidget(self.btn_cancel, 0)
        layout.addLayout(btn_row)

        # --- Logs ---
        self.log_area = QTextEdit()
        self.log_area.setReadOnly(True)
        self.log_area.setPlaceholderText("Logs...")
        layout.addWidget(self.log_area)

        self._last_scan = None

        # Restore saved settings, then localize
        self.restore_settings()
        self.update_ui_text()

    def toggle_language(self):
        self.current_lang = "zh" if self.current_lang == "en" else "en"
        self.update_ui_text()

    def update_ui_text(self):
        texts = TRANSLATIONS[self.current_lang]

        self.setWindowTitle(texts["title"])
        self.header.setText(texts["title"])
        self.btn_lang.setText(texts["lang_switch"])

        self.dir_group.setTitle(texts["grp_dir"])
        self.lbl_audio.setText(texts["audio_dir"])
        self.lbl_video.setText(texts["video_dir"])
        self.lbl_ffmpeg.setText(texts["ffmpeg_dir"])
        self.btn_audio.setText(texts["browse"])
        self.btn_video.setText(texts["browse"])
        self.btn_ffmpeg.setText(texts["browse"])

        self.settings_group.setTitle(texts["grp_settings"])
        self.lbl_fade.setText(texts["fade_time"])
        self.lbl_curve.setText(texts["fade_curve"])
        self.lbl_mode.setText(texts["length_mode"])

        # Repopulate mode combo with translated items, preserving selection
        idx = self.combo_mode.currentIndex()
        self.combo_mode.clear()
        self.combo_mode.addItems([texts["mode_audio"], texts["mode_video"]])
        self.combo_mode.setCurrentIndex(idx if idx >= 0 else 0)

        self.output_group.setTitle(texts["grp_output"])
        self.lbl_output.setText(texts["output_file"])
        self.lbl_res.setText(texts["resolution"])
        self.lbl_video_vol.setText(texts["video_volume"])
        self.lbl_audio_vol.setText(texts["audio_volume"])
        self.btn_output.setText(texts["browse"])

        # Repopulate resolution combo, preserving selection by data
        cur = self.combo_res.currentData()
        self.combo_res.blockSignals(True)
        self.combo_res.clear()
        for label, data in self.RES_PRESETS:
            self.combo_res.addItem(label, data)
        self.combo_res.addItem(texts["custom_res"], (0, 0))
        new_idx = self._find_res_index(cur)
        self.combo_res.setCurrentIndex(new_idx if new_idx >= 0 else 0)
        self.combo_res.blockSignals(False)
        self.on_res_changed()

        self.btn_run.setText(texts["start"])
        self.btn_cancel.setText(texts["cancel"])
        self.btn_scan.setText(texts["scan"])
        self.chk_fade.setText(texts["chk_fade"])
        self.chk_loudnorm.setText(texts["chk_loudnorm"])
        if getattr(self, "_last_scan", None) is None:
            self.lbl_preview.setText(texts["preview_hint"])
        else:
            self._render_preview()

    def browse_dir(self, line_edit):
        texts = TRANSLATIONS[self.current_lang]
        d = QFileDialog.getExistingDirectory(
            self, texts["select_dir"], line_edit.text()
        )
        if d:
            line_edit.setText(d)

    def browse_file(self, line_edit):
        texts = TRANSLATIONS[self.current_lang]
        f, _ = QFileDialog.getOpenFileName(
            self,
            texts["select_file"],
            line_edit.text(),
            "Executables (*.exe);;All Files (*.*)",
        )
        if f:
            line_edit.setText(f)

    def browse_save(self):
        texts = TRANSLATIONS[self.current_lang]
        f, _ = QFileDialog.getSaveFileName(
            self,
            texts["select_save"],
            self.output_input.text(),
            "MP4 Video (*.mp4);;All Files (*.*)",
        )
        if f:
            if not f.lower().endswith(".mp4"):
                f += ".mp4"
            self.output_input.setText(f)

    @staticmethod
    def format_duration(seconds):
        seconds = int(round(max(0.0, seconds)))
        m, s = divmod(seconds, 60)
        if m >= 60:
            h, m = divmod(m, 60)
            return f"{h}:{m:02d}:{s:02d}"
        return f"{m}:{s:02d}"

    def _render_preview(self):
        texts = TRANSLATIONS[self.current_lang]
        info = self._last_scan
        self.lbl_preview.setText(
            texts["preview_audio"].format(
                n=info["audio_count"], dur=self.format_duration(info["audio_total"])
            )
            + "\n"
            + texts["preview_video"].format(
                n=info["video_count"], dur=self.format_duration(info["video_total"])
            )
        )

    def scan_sources(self):
        texts = TRANSLATIONS[self.current_lang]
        self.btn_scan.setEnabled(False)
        self.status_label.setText(texts["scanning"])
        QApplication.processEvents()
        try:
            stitcher = MediaStitcher(
                audio_dir=self.audio_input.text(),
                video_dir=self.video_input.text(),
                crossfade_duration=self.spin_fade.value(),
                crossfade_curve=self.combo_curve.currentText(),
                ffmpeg_path=self.ffmpeg_input.text(),
            )
            self._last_scan = stitcher.scan_sources()
            self._render_preview()
            self.log(
                f"Scanned: {self._last_scan['audio_count']} audio, "
                f"{self._last_scan['video_count']} video files"
            )
        except Exception as e:
            self.log(f"Scan failed: {e}")
        finally:
            self.btn_scan.setEnabled(True)
            self.status_label.setText("")

    @staticmethod
    def _settings():
        # Portable ini settings next to the app (survives registry sandboxes too)
        return QSettings(
            os.path.join(os.getcwd(), "settings.ini"), QSettings.Format.IniFormat
        )

    def _find_res_index(self, target):
        """PyQt6's findData() cannot match tuple userData, so compare manually."""
        for i in range(self.combo_res.count()):
            if self.combo_res.itemData(i) == target:
                return i
        return -1

    def restore_settings(self):
        s = self._settings()
        self.current_lang = s.value("lang", "en")
        if self.current_lang not in ("en", "zh"):
            self.current_lang = "en"
        self.audio_input.setText(s.value("audio_dir", os.path.abspath("audio")))
        self.video_input.setText(s.value("video_dir", os.path.abspath("video")))
        self.ffmpeg_input.setText(
            s.value("ffmpeg_path", shutil.which("ffmpeg") or "ffmpeg")
        )
        self.output_input.setText(
            s.value("output_file", os.path.abspath("final_output.mp4"))
        )
        try:
            self.spin_fade.setValue(int(s.value("fade_time", "3")))
        except (TypeError, ValueError):
            pass
        ci = self.combo_curve.findText(s.value("curve", "tri"))
        if ci >= 0:
            self.combo_curve.setCurrentIndex(ci)
        self.combo_mode.setCurrentIndex(
            0 if s.value("length_mode", "audio") == "audio" else 1
        )
        try:
            res = str(s.value("resolution", "1920x1080")).lower().replace("x", "x")
            w, h = (int(p) for p in res.split("x")[:2])
        except (TypeError, ValueError, IndexError):
            w, h = 1920, 1080
        ri = self._find_res_index((w, h))
        if ri >= 0:
            self.combo_res.setCurrentIndex(ri)
        else:
            self.combo_res.setCurrentIndex(self.combo_res.count() - 1)  # custom
            self.spin_w.setValue(w)
            self.spin_h.setValue(h)
        try:
            self.spin_video_vol.setValue(float(s.value("video_volume", "100")))
            self.spin_audio_vol.setValue(float(s.value("audio_volume", "100")))
        except (TypeError, ValueError):
            pass
        self.chk_fade.setChecked(s.value("fade", "1") == "1")
        self.chk_loudnorm.setChecked(s.value("loudnorm", "1") == "1")
        self.on_res_changed()

    def save_settings(self):
        s = self._settings()
        s.setValue("lang", self.current_lang)
        s.setValue("audio_dir", self.audio_input.text())
        s.setValue("video_dir", self.video_input.text())
        s.setValue("ffmpeg_path", self.ffmpeg_input.text())
        s.setValue("output_file", self.output_input.text())
        s.setValue("fade_time", str(self.spin_fade.value()))
        s.setValue("curve", self.combo_curve.currentText())
        s.setValue(
            "length_mode",
            "audio" if self.combo_mode.currentIndex() == 0 else "video",
        )
        w, h = self.combo_res.currentData()
        if (w, h) == (0, 0):
            w, h = self.spin_w.value(), self.spin_h.value()
        s.setValue("resolution", f"{w}x{h}")
        s.setValue("video_volume", str(self.spin_video_vol.value()))
        s.setValue("audio_volume", str(self.spin_audio_vol.value()))
        s.setValue("fade", "1" if self.chk_fade.isChecked() else "0")
        s.setValue("loudnorm", "1" if self.chk_loudnorm.isChecked() else "0")

    def closeEvent(self, event):
        self.save_settings()
        super().closeEvent(event)

    def on_res_changed(self):
        """Enable/disable the custom width/height spinboxes."""
        w, h = self.combo_res.currentData() or (0, 0)
        custom = (w, h) == (0, 0)
        self.spin_w.setEnabled(custom)
        self.spin_h.setEnabled(custom)

    def current_resolution(self):
        w, h = self.combo_res.currentData() or (0, 0)
        if (w, h) == (0, 0):
            w, h = self.spin_w.value(), self.spin_h.value()
        return f"{w}x{h}"

    def log(self, msg):
        self.log_area.append(msg)
        sb = self.log_area.verticalScrollBar()
        sb.setValue(sb.maximum())

    def start_processing(self):
        texts = TRANSLATIONS[self.current_lang]
        audio_dir = self.audio_input.text()
        video_dir = self.video_input.text()
        ffmpeg_path = self.ffmpeg_input.text()
        output_file = self.output_input.text()
        fade_time = self.spin_fade.value()
        curve = self.combo_curve.currentText()
        length_mode = "audio" if self.combo_mode.currentIndex() == 0 else "video"
        resolution = self.current_resolution()
        video_volume = self.spin_video_vol.value() / 100.0
        audio_volume = self.spin_audio_vol.value() / 100.0
        fade_in = 2.0 if self.chk_fade.isChecked() else 0.0
        fade_out = 3.0 if self.chk_fade.isChecked() else 0.0
        enable_loudnorm = self.chk_loudnorm.isChecked()

        # Disable buttons
        self.btn_run.setEnabled(False)
        self.btn_run.setText(texts["processing"])
        self.btn_cancel.setEnabled(True)
        self.progress_bar.setValue(0)
        self.status_label.setText("")
        self.log_area.clear()

        # Instantiate Stitcher
        stitcher = MediaStitcher(
            audio_dir=audio_dir,
            video_dir=video_dir,
            output_file=output_file,
            crossfade_duration=fade_time,
            crossfade_curve=curve,
            ffmpeg_path=ffmpeg_path,
            length_mode=length_mode,
            target_resolution=resolution,
            video_volume=video_volume,
            audio_volume=audio_volume,
            fade_in=fade_in,
            fade_out=fade_out,
            enable_loudnorm=enable_loudnorm,
        )

        # Start Thread
        self.worker = Worker(stitcher)
        self.worker.log_signal.connect(self.log)
        self.worker.progress_signal.connect(self.on_progress)
        self.worker.finished_signal.connect(self.on_finished)
        self.worker.cancelled_signal.connect(self.on_cancelled)
        self.worker.start()

    def cancel_processing(self):
        if hasattr(self, "worker"):
            self.worker.cancel()
            self.btn_cancel.setEnabled(False)
            self.status_label.setText(TRANSLATIONS[self.current_lang]["cancelled"])

    def on_progress(self, percent, stage):
        self.progress_bar.setValue(int(percent))
        self.status_label.setText(f"{stage} — {int(percent)}%")

    def on_cancelled(self):
        texts = TRANSLATIONS[self.current_lang]
        self.btn_run.setEnabled(True)
        self.btn_run.setText(texts["start"])
        self.btn_cancel.setEnabled(False)
        QMessageBox.information(self, texts["cancelled"], texts["cancelled_msg"])

    def on_finished(self, success):
        texts = TRANSLATIONS[self.current_lang]
        self.btn_run.setEnabled(True)
        self.btn_run.setText(texts["start"])
        self.btn_cancel.setEnabled(False)
        if success:
            self.progress_bar.setValue(100)
            self.status_label.setText(texts["done"])
            QApplication.beep()
            output = self.worker.stitcher.output_file
            box = QMessageBox(self)
            box.setWindowTitle(texts["done"])
            box.setText(texts["done_msg"])
            box.setInformativeText(os.path.basename(output))
            btn_open = box.addButton(
                texts["open_folder"], QMessageBox.ButtonRole.ActionRole
            )
            btn_play = box.addButton(texts["play"], QMessageBox.ButtonRole.ActionRole)
            box.addButton(QMessageBox.StandardButton.Ok)
            box.exec()
            clicked = box.clickedButton()
            if clicked is btn_open and os.path.dirname(output):
                QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(output)))
            elif clicked is btn_play:
                QDesktopServices.openUrl(QUrl.fromLocalFile(output))
        else:
            QMessageBox.critical(self, texts["error"], texts["error_msg"])


if __name__ == "__main__":
    app = QApplication(sys.argv)
    qdarktheme.setup_theme(custom_colors={"primary": "#4CAF50"})

    window = MainWindow()
    window.show()
    sys.exit(app.exec())
