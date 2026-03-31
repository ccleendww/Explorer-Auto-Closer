import sys
import time
import os
import ctypes
import ctypes.wintypes as wt
from PySide6.QtWidgets import (QApplication, QMainWindow, QFileDialog, 
                               QWidget, QSystemTrayIcon, QMenu, QStyle, 
                               QVBoxLayout, QHBoxLayout, QTextBrowser,
                               QLabel, QSpinBox, QPushButton)
from PySide6.QtGui import QAction, QDesktopServices, QIcon
from PySide6.QtCore import QThread, Signal, QSettings, QUrl, QEvent, QTimer

from themes import DARK_THEME, LIGHT_THEME

import win32com.client
from urllib.parse import unquote, urlparse

# ==========================================
# Win32 API 定义
# ==========================================
user32 = ctypes.WinDLL('user32', use_last_error=True)

EnumWindows = user32.EnumWindows
EnumWindowsProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
GetClassName = user32.GetClassNameW
GetWindowText = user32.GetWindowTextW
IsWindowVisible = user32.IsWindowVisible
GetForegroundWindow = user32.GetForegroundWindow
IsWindow = user32.IsWindow
PostMessage = user32.PostMessageW

WM_CLOSE = 0x0010

def enum_explorer_windows():
    results = []
    def _cb(hwnd, lparam):
        if not IsWindowVisible(hwnd):
            return True
        cls_buf = ctypes.create_unicode_buffer(256)
        GetClassName(hwnd, cls_buf, ctypes.sizeof(cls_buf))
        clsname = cls_buf.value
        if clsname not in ("CabinetWClass", "ExploreWClass", "ExplorerWClass"):
            return True
        text_buf = ctypes.create_unicode_buffer(1024)
        GetWindowText(hwnd, text_buf, ctypes.sizeof(text_buf))
        title = text_buf.value
        results.append((hwnd, clsname, title))
        return True
    
    cb_func = EnumWindowsProc(_cb)
    EnumWindows(cb_func, 0)
    return results



def extract_path_from_title(title):
    if not title:
        return None
    cleaned = title.replace(' - 文件管理器', '').replace(' - File Explorer', '').strip()
    if ':' in cleaned or cleaned.startswith('\\\\'):
        return cleaned
    return cleaned


def get_explorer_path_by_hwnd(hwnd: int):
    """
    通过 Shell.Application COM 接口根据窗口句柄获取资源管理器的真实绝对路径。
    """
    try:
        shell = win32com.client.Dispatch('Shell.Application')
        for window in shell.Windows():
            try:
                if int(window.HWND) == int(hwnd):
                    # 1. 尝试从 Document.Folder.Self.Path 获取真实路径
                    try:
                        doc = getattr(window, 'Document', None)
                        if doc is not None:
                            folder = getattr(doc, 'Folder', None)
                            if folder is not None:
                                path = getattr(getattr(folder, 'Self', None), 'Path', None)
                                if path:
                                    return str(path)
                    except Exception:
                        pass
                    
                    # 2. 回退机制：解析 LocationURL (例如 file:///C:/Users/...)
                    try:
                        url = getattr(window, 'LocationURL', '')
                        if url and url.startswith('file:///'):
                            parsed = urlparse(url)
                            p = unquote(parsed.path)
                            # 清理前导斜杠并转换为 Windows 反斜杠
                            if p.startswith('/') and len(p) > 2 and p[2] == ':':
                                p = p.lstrip('/')
                            return p.replace('/', '\\')
                    except Exception:
                        pass
            except Exception:
                continue
    except Exception:
        return None
    return None


def get_runtime_base_dir():
    """
    获取运行时资源目录。
    对 Nuitka onefile，优先使用 __compiled__.containing_dir，
    这样可以定位到最终 exe 所在目录，而不是临时解包目录。
    """
    compiled = globals().get("__compiled__")
    if compiled is not None:
        containing_dir = getattr(compiled, "containing_dir", None)
        if containing_dir:
            return containing_dir

    return os.path.dirname(os.path.abspath(sys.argv[0]))
# ==========================================
# 核心监控线程
# ==========================================
class ExplorerMonitorThread(QThread):
    log_signal = Signal(str)

    def __init__(self, threshold, poll):
        super().__init__()
        self.threshold = threshold
        self.poll = poll
        self._is_running = True
        self.last_active = {}

    def update_params(self, threshold, poll):
        """动态更新监控参数"""
        self.threshold = threshold
        self.poll = poll
        self.log_signal.emit(f"[*] 参数已更新 | 阈值: {self.threshold}s | 轮询: {self.poll}s")

    def run(self):
        self.log_signal.emit(f"[*] 监控已启动 | 阈值: {self.threshold}s | 轮询: {self.poll}s")
        
        while self._is_running:
            now = time.time()
            items = enum_explorer_windows()
            fg = GetForegroundWindow()

            for hwnd, cls, title in items:
                if hwnd not in self.last_active:
                    self.last_active[hwnd] = now
                    self.log_signal.emit(f"[+] 发现新窗口 hwnd={hwnd} title='{title}'")
                if hwnd == fg:
                    self.last_active[hwnd] = now

            for hwnd in list(self.last_active.keys()):
                if not IsWindow(hwnd):
                    self.last_active.pop(hwnd, None)

            for hwnd, last in list(self.last_active.items()):
                inactive = now - last
                if inactive > self.threshold:
                    buf = ctypes.create_unicode_buffer(1024)
                    GetWindowText(hwnd, buf, ctypes.sizeof(buf))
                    title = buf.value
                    path = get_explorer_path_by_hwnd(hwnd)

# 使用 HTML 格式重构日志
                    log_msg = f"[-] 关闭超时窗口 hwnd={hwnd} 非激活 {inactive:.0f}s<br>"
                    log_msg += f"&nbsp;&nbsp;&nbsp;&nbsp;标题: {title}"
                    
                    if path:
                        # 将 Windows 路径的反斜杠替换为正斜杠，以符合标准的 URI 规范
                        uri = QUrl.fromLocalFile(path).toString()
                        # 构建 file:/// 协议的点击链接
                        log_msg += f"<br>&nbsp;&nbsp;&nbsp;&nbsp;路径: <a href='{uri}'>{path}</a>"
                    self.log_signal.emit(log_msg)
                    PostMessage(hwnd, WM_CLOSE, 0, 0)
                    self.last_active.pop(hwnd, None)

            # 分段睡眠，确保在修改轮询时间或退出时能快速响应
            for _ in range(int(self.poll * 10)):
                if not self._is_running:
                    break
                time.sleep(0.1)

    def stop(self):
        self._is_running = False
        self.log_signal.emit("[*] 监控已停止")

# ==========================================
# 主界面
# ==========================================
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Explorer Auto Closer")
        self.resize(800, 500)

        self.settings = QSettings("MyCompany", "ExplorerAutoCloser")
        self.load_settings()

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        control_layout = QHBoxLayout()
        control_layout.setContentsMargins(10, 10, 10, 10)
        control_layout.setSpacing(15)
        
        control_container = QWidget()
        control_container.setLayout(control_layout)

        control_layout.addWidget(QLabel("Threshold (s):"))
        self.spin_threshold = QSpinBox()
        self.spin_threshold.setRange(10, 86400)
        self.spin_threshold.setValue(self.current_threshold)
        control_layout.addWidget(self.spin_threshold)

        control_layout.addWidget(QLabel("Poll Interval (s):"))
        self.spin_poll = QSpinBox()
        self.spin_poll.setRange(1, 3600)
        self.spin_poll.setValue(self.current_poll)
        control_layout.addWidget(self.spin_poll)

        self.btn_apply = QPushButton("Apply & Save")
        self.btn_apply.clicked.connect(self.apply_and_save_settings)
        control_layout.addWidget(self.btn_apply)

        # 新增：主题切换按钮
        self.btn_theme = QPushButton("Toggle Theme")
        self.btn_theme.clicked.connect(self.toggle_theme)
        control_layout.addWidget(self.btn_theme)
        
        control_layout.addStretch()

        main_layout.addWidget(control_container)

        self.terminal = QTextBrowser()
        self.terminal.setReadOnly(True)
        # 核心修正：彻底剥夺 QTextBrowser 处理任何链接（包括本地文件）的权限
        self.terminal.setOpenLinks(False) 
        
        # 所有的点击行为严格移交给我们自定义的函数
        self.terminal.anchorClicked.connect(self.open_local_path)
        main_layout.addWidget(self.terminal)
        # main_layout.addWidget(self.terminal)

        self.init_menus()
        self.status_bar = self.statusBar()
        self.status_bar.showMessage("Ready")
        self.init_tray()

        # 初始应用主题
        self.apply_theme(self.current_theme)

        self.monitor_thread = ExplorerMonitorThread(
            threshold=self.current_threshold, 
            poll=self.current_poll
        )
        self.monitor_thread.log_signal.connect(self.append_log)
        self.monitor_thread.start()

    def load_settings(self):
        self.current_threshold = int(self.settings.value("threshold", 900))
        self.current_poll = int(self.settings.value("poll", 60))
        # 默认加载深色主题
        self.current_theme = self.settings.value("theme", "dark")

    def toggle_theme(self):
        self.current_theme = "light" if self.current_theme == "dark" else "dark"
        self.settings.setValue("theme", self.current_theme)
        self.apply_theme(self.current_theme)
        self.status_bar.showMessage(f"Theme switched to {self.current_theme}")

    def apply_theme(self, theme):
        if theme == "dark":
            self.setStyleSheet(DARK_THEME)
        else:
            self.setStyleSheet(LIGHT_THEME)

    def apply_and_save_settings(self):
        new_threshold = self.spin_threshold.value()
        new_poll = self.spin_poll.value()

        self.settings.setValue("threshold", new_threshold)
        self.settings.setValue("poll", new_poll)

        self.current_threshold = new_threshold
        self.current_poll = new_poll

        self.monitor_thread.update_params(new_threshold, new_poll)
        self.status_bar.showMessage("Settings saved and applied.")

    def init_menus(self):
        menu_bar = self.menuBar()
        file_menu = menu_bar.addMenu("View")
        
        clear_action = QAction("Clear Terminal", self)
        clear_action.triggered.connect(self.terminal.clear)
        file_menu.addAction(clear_action)

    def load_app_icon(self):
        """优先加载自定义 ico；打包后找不到时回退到系统图标。"""
        candidate_dirs = []

        runtime_dir = get_runtime_base_dir()
        if runtime_dir:
            candidate_dirs.append(runtime_dir)

        candidate_dirs.extend([
            os.path.dirname(os.path.abspath(sys.argv[0])),
            os.path.dirname(os.path.abspath(__file__)),
        ])

        seen = set()
        for base_dir in candidate_dirs:
            if not base_dir or base_dir in seen:
                continue
            seen.add(base_dir)

            icon_path = os.path.join(base_dir, "app.ico")
            if os.path.exists(icon_path):
                icon = QIcon(icon_path)
                if not icon.isNull():
                    return icon

        return self.style().standardIcon(QStyle.SP_ComputerIcon)

    def init_tray(self):
            if not QSystemTrayIcon.isSystemTrayAvailable():
                self.append_log("[!] 当前系统托盘不可用，无法显示托盘图标")
                return

            icon = self.load_app_icon()

            self.setWindowIcon(icon)
            QApplication.instance().setWindowIcon(icon)
            
            self.tray_icon = QSystemTrayIcon(self)
            self.tray_icon.setIcon(icon)
            self.tray_icon.setToolTip("Explorer Auto Closer")

            tray_menu = QMenu()
            show_action = QAction("Show Window", self)
            show_action.triggered.connect(self.showNormal)
            tray_menu.addAction(show_action)

            quit_action = QAction("Quit", self)
            quit_action.triggered.connect(self.quit_app) 
            tray_menu.addAction(quit_action)

            self.tray_icon.setContextMenu(tray_menu)
            self.tray_icon.activated.connect(self.on_tray_activated)
            self.tray_icon.show()

    def append_log(self, message):
        self.terminal.append(message)
        scrollbar = self.terminal.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def open_local_path(self, url: QUrl):
        """
        拦截点击事件，强制调用 Windows 默认程序（资源管理器）打开该路径
        """
        QDesktopServices.openUrl(url)
    def on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.showNormal()
            self.activateWindow()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and self.isMinimized():
            QTimer.singleShot(0, self.hide)
            if hasattr(self, "tray_icon"):
                self.tray_icon.showMessage(
                    "Running",
                    "Application minimized to tray.",
                    QSystemTrayIcon.MessageIcon.Information,
                    2000,
                )

    def closeEvent(self, event):
        event.ignore()
        self.hide()

    def quit_app(self):
        if self.monitor_thread.isRunning():
            self.monitor_thread.stop()
            self.monitor_thread.wait()
        QApplication.instance().quit()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())