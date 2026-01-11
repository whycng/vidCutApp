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
    QComboBox,
    QTextEdit,
    QMessageBox,
)
from PyQt6.QtCore import QThread, pyqtSignal, Qt
from PyQt6.QtGui import QDragEnterEvent, QDropEvent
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
        "start": "START PROCESSING",
        "processing": "Processing...",
        "done": "Done",
        "done_msg": "Processing Complete Successfully!",
        "error": "Error",
        "error_msg": "Processing Failed. Check logs.",
        "lang_switch": "中文",
        "select_dir": "Select Directory",
        "select_file": "Select File",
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
        "start": "开始处理",
        "processing": "处理中...",
        "done": "完成",
        "done_msg": "处理成功完成！",
        "error": "错误",
        "error_msg": "处理失败，请查看日志。",
        "lang_switch": "English",
        "select_dir": "选择文件夹",
        "select_file": "选择文件",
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

    def __init__(self, stitcher):
        super().__init__()
        self.stitcher = stitcher
        # hook up the callback
        self.stitcher.log_callback = self.emit_log

    def emit_log(self, message):
        self.log_signal.emit(message)

    def run(self):
        success = self.stitcher.run()
        self.finished_signal.emit(success)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.current_lang = "en"
        self.setWindowTitle("VidCut - Media Stitcher")
        self.resize(650, 600)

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

        self.settings_group.setLayout(settings_layout)
        layout.addWidget(self.settings_group)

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
        layout.addWidget(self.btn_run)

        # --- Logs ---
        self.log_area = QTextEdit()
        self.log_area.setReadOnly(True)
        self.log_area.setPlaceholderText("Logs...")
        layout.addWidget(self.log_area)

        # Initialize Text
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

        self.btn_run.setText(texts["start"])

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

    def log(self, msg):
        self.log_area.append(msg)
        sb = self.log_area.verticalScrollBar()
        sb.setValue(sb.maximum())

    def start_processing(self):
        texts = TRANSLATIONS[self.current_lang]
        audio_dir = self.audio_input.text()
        video_dir = self.video_input.text()
        ffmpeg_path = self.ffmpeg_input.text()
        fade_time = self.spin_fade.value()
        curve = self.combo_curve.currentText()

        # Disable button
        self.btn_run.setEnabled(False)
        self.btn_run.setText(texts["processing"])
        self.log_area.clear()

        # Instantiate Stitcher
        stitcher = MediaStitcher(
            audio_dir=audio_dir,
            video_dir=video_dir,
            crossfade_duration=fade_time,
            crossfade_curve=curve,
            ffmpeg_path=ffmpeg_path,
        )

        # Start Thread
        self.worker = Worker(stitcher)
        self.worker.log_signal.connect(self.log)
        self.worker.finished_signal.connect(self.on_finished)
        self.worker.start()

    def on_finished(self, success):
        texts = TRANSLATIONS[self.current_lang]
        self.btn_run.setEnabled(True)
        self.btn_run.setText(texts["start"])
        if success:
            QMessageBox.information(self, texts["done"], texts["done_msg"])
        else:
            QMessageBox.critical(self, texts["error"], texts["error_msg"])


if __name__ == "__main__":
    app = QApplication(sys.argv)
    qdarktheme.setup_theme(custom_colors={"primary": "#4CAF50"})

    window = MainWindow()
    window.show()
    sys.exit(app.exec())
