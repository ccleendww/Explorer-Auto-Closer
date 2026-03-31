import sys
import time
import ctypes
import ctypes.wintypes as wt
from PySide6.QtWidgets import (QApplication, QMainWindow, QFileDialog, 
                               QWidget, QSystemTrayIcon, QMenu, QStyle, 
                               QVBoxLayout, QPlainTextEdit)
from PySide6.QtGui import QAction, QFont
from PySide6.QtCore import QThread, Signal

# ==========================================
# Win32 API 定义 (与原脚本保持一致)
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
    # 定义信号，用于向主界面发送日志文本
    log_signal = Signal(str)

    def __init__(self, threshold=900.0, poll=60.0):
        super().__init__()
        self.threshold = threshold
        self.poll = poll
        self._is_running = True
        self.last_active = {}

    def run(self):
        self.log_signal.emit(f"[*] 监控已启动 | 阈值: {self.threshold}s | 轮询: {self.poll}s")
        
        while self._is_running:
            now = time.time()
            items = enum_explorer_windows()
            fg = GetForegroundWindow()

            # 1. 记录与更新窗口活动
            for hwnd, cls, title in items:
                if hwnd not in self.last_active:
                    self.last_active[hwnd] = now
                    self.log_signal.emit(f"[+] 发现新窗口 hwnd={hwnd} title='{title}'")
                if hwnd == fg:
                    self.last_active[hwnd] = now

            # 2. 清理已销毁的句柄
            for hwnd in list(self.last_active.keys()):
                if not IsWindow(hwnd):
                    self.last_active.pop(hwnd, None)

            # 3. 检查超时并关闭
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

            # 避免 CPU 占用过高，分段睡眠以便能及时响应 _is_running 状态变更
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

        # 1. 构建极简 UI (中央部件与布局)
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(0, 0, 0, 0) # 消除边缘留白

        # 创建类似终端的文本框
        self.terminal = QPlainTextEdit()
        self.terminal.setReadOnly(True)
        # 极简纯黑白样式配置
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
        layout.addWidget(self.terminal)

        # 2. 初始化菜单、状态栏、托盘
        self.init_menus()
        self.status_bar = self.statusBar()
        self.status_bar.showMessage("Ready")
        self.init_tray()

        # 3. 启动后台监控线程
        self.monitor_thread = ExplorerMonitorThread(threshold=900.0, poll=5.0) # 这里为了测试调快了轮询时间
        self.monitor_thread.log_signal.connect(self.append_log)
        self.monitor_thread.start()

    def init_menus(self):
        menu_bar = self.menuBar()
        file_menu = menu_bar.addMenu("File")
        
        open_action = QAction("Open Path...", self)
        open_action.triggered.connect(self.open_directory)
        file_menu.addAction(open_action)

        clear_action = QAction("Clear Terminal", self)
        clear_action.triggered.connect(self.terminal.clear)
        file_menu.addAction(clear_action)

    def init_tray(self):
        icon = self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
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
        """将后台线程发来的信息追加到终端面板"""
        self.terminal.appendPlainText(message)
        # 自动滚动到底部
        scrollbar = self.terminal.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.showNormal()
            self.activateWindow()

    def open_directory(self):
        directory_path = QFileDialog.getExistingDirectory(
            self, "Select Directory", "",
            QFileDialog.Option.ShowDirsOnly | QFileDialog.Option.DontResolveSymlinks
        )
        if directory_path:
            self.status_bar.showMessage(f"Opened: {directory_path}")

    def closeEvent(self, event):
        event.ignore()
        self.hide()
        self.tray_icon.showMessage("Running", "Application minimized to tray.", 
                                   QSystemTrayIcon.MessageIcon.Information, 2000)

    def quit_app(self):
        """确保在退出应用前安全关闭后台线程"""
        if self.monitor_thread.isRunning():
            self.monitor_thread.stop()
            self.monitor_thread.wait() # 阻塞等待线程安全结束
        QApplication.instance().quit()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())