import sys
import time
import ctypes
import ctypes.wintypes as wt
from PySide6.QtWidgets import (QApplication, QMainWindow, QFileDialog, 
                               QWidget, QSystemTrayIcon, QMenu, QStyle, 
                               QVBoxLayout, QHBoxLayout, QPlainTextEdit,
                               QLabel, QSpinBox, QPushButton)
from PySide6.QtGui import QAction
from PySide6.QtCore import QThread, Signal, QSettings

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
                    path = extract_path_from_title(title)

                    log_msg = f"[-] 关闭超时窗口 hwnd={hwnd} 非激活 {inactive:.0f}s\n"
                    log_msg += f"    标题: {title}\n"
                    if path:
                        log_msg += f"    路径: {path}"
                    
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

        # 1. 初始化配置管理器 (储存于注册表)
        self.settings = QSettings("MyCompany", "ExplorerAutoCloser")
        self.load_settings()

        # 2. 构建极简 UI
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 顶部控制栏布局
        control_layout = QHBoxLayout()
        control_layout.setContentsMargins(10, 10, 10, 10)
        control_layout.setSpacing(15)

        # 样式表：极简黑白，去除特殊符号和多余边框
        control_style = """
            QLabel { color: #FFFFFF; font-family: Consolas; font-size: 10pt; }
            QSpinBox { 
                background-color: #222222; color: #FFFFFF; 
                border: 1px solid #555555; padding: 3px; font-family: Consolas;
            }
            QPushButton { 
                background-color: #333333; color: #FFFFFF; 
                border: 1px solid #555555; padding: 5px 15px; font-family: Consolas;
            }
            QPushButton:hover { background-color: #555555; }
            QPushButton:pressed { background-color: #111111; }
            QWidget { background-color: #111111; }
        """
        
        # 控制栏容器
        control_container = QWidget()
        control_container.setStyleSheet(control_style)
        control_container.setLayout(control_layout)

        # 添加控件：阈值
        control_layout.addWidget(QLabel("Threshold (s):"))
        self.spin_threshold = QSpinBox()
        self.spin_threshold.setRange(10, 86400) # 最小10秒，最大1天
        self.spin_threshold.setValue(self.current_threshold)
        control_layout.addWidget(self.spin_threshold)

        # 添加控件：轮询间隔
        control_layout.addWidget(QLabel("Poll Interval (s):"))
        self.spin_poll = QSpinBox()
        self.spin_poll.setRange(1, 3600)
        self.spin_poll.setValue(self.current_poll)
        control_layout.addWidget(self.spin_poll)

        # 添加控件：应用与保存按钮
        self.btn_apply = QPushButton("Apply & Save")
        self.btn_apply.clicked.connect(self.apply_and_save_settings)
        control_layout.addWidget(self.btn_apply)
        
        control_layout.addStretch() # 将控件推向左侧

        main_layout.addWidget(control_container)

        # 终端文本框
        self.terminal = QPlainTextEdit()
        self.terminal.setReadOnly(True)
        self.terminal.setStyleSheet("""
            QPlainTextEdit {
                background-color: #000000;
                color: #FFFFFF;
                font-family: Consolas, 'Courier New', monospace;
                font-size: 10pt;
                border: none;
                padding: 10px;
            }
        """)
        main_layout.addWidget(self.terminal)

        # 3. 初始化组件
        self.init_menus()
        self.status_bar = self.statusBar()
        self.status_bar.showMessage("Ready")
        self.status_bar.setStyleSheet("background-color: #111111; color: #FFFFFF; font-family: Consolas;")
        self.init_tray()

        # 4. 启动后台监控线程
        self.monitor_thread = ExplorerMonitorThread(
            threshold=self.current_threshold, 
            poll=self.current_poll
        )
        self.monitor_thread.log_signal.connect(self.append_log)
        self.monitor_thread.start()

    def load_settings(self):
        """从注册表加载配置，如果不存在则使用默认值"""
        self.current_threshold = int(self.settings.value("threshold", 900))
        self.current_poll = int(self.settings.value("poll", 60))

    def apply_and_save_settings(self):
        """读取控件值，保存到注册表，并同步给后台线程"""
        new_threshold = self.spin_threshold.value()
        new_poll = self.spin_poll.value()

        # 保存到 QSettings
        self.settings.setValue("threshold", new_threshold)
        self.settings.setValue("poll", new_poll)

        # 更新实例变量
        self.current_threshold = new_threshold
        self.current_poll = new_poll

        # 同步给正在运行的线程
        self.monitor_thread.update_params(new_threshold, new_poll)
        self.status_bar.showMessage("Settings saved and applied.")

    def init_menus(self):
        menu_bar = self.menuBar()
        menu_bar.setStyleSheet("background-color: #111111; color: #FFFFFF;")
        file_menu = menu_bar.addMenu("File")
        
        clear_action = QAction("Clear Terminal", self)
        clear_action.triggered.connect(self.terminal.clear)
        file_menu.addAction(clear_action)

    def init_tray(self):
        # 兼容 Nuitka 与原生 Python 的绝对路径解析
        if "__compiled__" in globals() or getattr(sys, 'frozen', False):
            # 编译环境：获取原始 .exe 所在的绝对目录，而非临时解压目录
            application_path = os.path.dirname(os.path.abspath(sys.argv[0]))
        else:
            # 源码环境：获取当前 .py 脚本所在的绝对目录
            application_path = os.path.dirname(os.path.abspath(__file__))
            
        icon_path = os.path.join(application_path, "app.ico")
        icon = QIcon(icon_path)
        
        self.tray_icon = QSystemTrayIcon(self)
        self.tray_icon.setIcon(icon)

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
        self.terminal.appendPlainText(message)
        scrollbar = self.terminal.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.showNormal()
            self.activateWindow()

    def closeEvent(self, event):
        event.ignore()
        self.hide()
        self.tray_icon.showMessage("Running", "Application minimized to tray.", 
                                   QSystemTrayIcon.MessageIcon.Information, 2000)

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