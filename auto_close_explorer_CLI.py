#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
自动关闭 Explorer 窗口（基于脚本运行期间的活动记录）。

说明:
- 该脚本持续运行，记录在脚本运行期每个 Explorer 窗口的最后激活时间。
- 当某窗口在超过阈值（秒）内未被激活时，脚本会发送 `WM_CLOSE` 关闭该窗口。
- 推荐先使用 `--dry-run` 模式查看将被关闭的窗口，确认无误后再实际关闭。

注意: 本脚本只在脚本启动后记录激活时间，无法回溯历史激活时间。
"""

from __future__ import annotations
import time
import argparse
import ctypes
import ctypes.wintypes as wt
from typing import Dict, Tuple
import threading
import subprocess
from pathlib import Path

from ctypes import byref, sizeof
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress
from rich.style import Style

console = Console()

try:
    import win32com.client as win32com_client
except Exception:
    win32com_client = None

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

# --- 系统托盘支持（Windows Shell_NotifyIcon）
class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("hWnd", wt.HWND),
        ("uID", wt.UINT),
        ("uFlags", wt.UINT),
        ("uCallbackMessage", wt.UINT),
        ("hIcon", wt.HICON),
        ("szTip", wt.WCHAR * 128),
        ("dwState", wt.DWORD),
        ("dwStateMask", wt.DWORD),
        ("szInfo", wt.WCHAR * 256),
        ("uTimeoutOrVersion", wt.UINT),
        ("szInfoTitle", wt.WCHAR * 64),
        ("dwInfoFlags", wt.DWORD),
        ("guidItem", wt.BYTE * 16),
        ("hBalloonIcon", wt.HICON),
    ]

Shell_NotifyIcon = ctypes.windll.shell32.Shell_NotifyIconW
NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004


class TrayIcon:
    """简单的托盘图标管理：在后台线程注册一个隐藏窗口并在通知区显示图标。"""
    def __init__(self, tip: str = '自动关闭 Explorer'):
        self.tip = tip
        self.hwnd = None
        self._running = False
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        # 从通知区移除图标
        try:
            nid = NOTIFYICONDATAW()
            nid.cbSize = sizeof(nid)
            nid.hWnd = self.hwnd or 0
            nid.uID = 1
            Shell_NotifyIcon(NIM_DELETE, byref(nid))
        except Exception:
            pass

    def _run(self) -> None:
        # 注册一个简单窗口以供 Shell_NotifyIcon 使用消息回调
        WNDPROCTYPE = ctypes.WINFUNCTYPE(wt.LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

        def _wndproc(hwnd, msg, wparam, lparam):
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        hinstance = ctypes.windll.kernel32.GetModuleHandleW(None)

        class_name = 'AutoCloseExplorerTrayWnd'
        wndclass = wt.WNDCLASS()
        wndclass.lpfnWndProc = WNDPROCTYPE(_wndproc)
        wndclass.hInstance = hinstance
        wndclass.lpszClassName = class_name
        try:
            atom = user32.RegisterClassW(ctypes.byref(wndclass))
        except Exception:
            atom = 0

        hwnd = user32.CreateWindowExW(0, class_name, class_name, 0, 0, 0, 0, 0, 0, 0, hinstance, None)
        self.hwnd = hwnd

        # 载入系统默认图标（IDI_APPLICATION）
        hicon = user32.LoadIconW(0, ctypes.c_wchar_p(32512))

        nid = NOTIFYICONDATAW()
        nid.cbSize = sizeof(nid)
        nid.hWnd = hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = 0x0400 + 20
        nid.hIcon = hicon
        nid.szTip = self.tip

        Shell_NotifyIcon(NIM_ADD, byref(nid))

        # 简单消息循环，直到 stop 被调用
        msg = wt.MSG()
        while self._running:
            res = user32.PeekMessageW(ctypes.byref(msg), hwnd, 0, 0, 1)
            if res:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            time.sleep(0.1)

        # 清理图标（重复确保移除）
        try:
            Shell_NotifyIcon(NIM_DELETE, byref(nid))
        except Exception:
            pass

def enum_explorer_windows() -> list[Tuple[int, str, str]]:
    """返回当前可见的 Explorer 窗口列表: (hwnd, classname, title)"""
    results: list[Tuple[int, str, str]] = []

    @EnumWindowsProc
    def _cb(hwnd: int, lparam: int) -> int:
        if not IsWindowVisible(hwnd):
            return True
        cls_buf = ctypes.create_unicode_buffer(256)
        GetClassName(hwnd, cls_buf, ctypes.sizeof(cls_buf))
        clsname = cls_buf.value
        # 常见的资源管理器窗口类名
        if clsname not in ("CabinetWClass", "ExploreWClass", "ExplorerWClass"):
            return True
        text_buf = ctypes.create_unicode_buffer(1024)
        GetWindowText(hwnd, text_buf, ctypes.sizeof(text_buf))
        title = text_buf.value
        results.append((hwnd, clsname, title))
        return True

    EnumWindows(_cb, 0)
    return results

def extract_path_from_title(title: str) -> str | None:
    """
    从 Explorer 窗口标题提取路径。
    Windows Explorer 通常在标题中显示当前路径。
    例如: "C:\\Users\\Documents" 或 "Documents"
    """
    if not title:
        return None
    
    # 常见的 Explorer 标题格式：
    # - "C:\Users\..." (完整路径)
    # - "文件夹名" (仅文件夹名)
    # - "文件夹名 - 文件管理器" (带后缀)
    
    # 移除常见的后缀
    cleaned = title.replace(' - 文件管理器', '').replace(' - File Explorer', '').strip()
    
    # 检查是否看起来像路径
    if ':' in cleaned or cleaned.startswith('\\\\'):
        return cleaned
    
    return cleaned


def get_explorer_path_by_hwnd(hwnd: int) -> str | None:
    """
    尝试通过 Shell.Application COM 接口根据窗口句柄获取资源管理器的完整路径。
    如果不可用或未找到则返回 None。
    """
    if win32com_client is None:
        return None
    try:
        shell = win32com_client.Dispatch('Shell.Application')
        for window in shell.Windows():
            try:
                if int(window.HWND) == int(hwnd):
                    # 尝试从 Document.Folder.Self.Path 获取路径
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
                    # 回退到 LocationURL（file:///...）
                    try:
                        url = getattr(window, 'LocationURL', '')
                        if url and url.startswith('file:///'):
                            from urllib.parse import unquote, urlparse
                            parsed = urlparse(url)
                            p = unquote(parsed.path)
                            # 去掉前导 '/'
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

def reopen_explorer_path(path: str) -> bool:
    """
    直接使用 subprocess 打开资源管理器窗口。
    返回是否成功打开。
    """
    try:
        # 规范化路径
        normalized_path = str(Path(path).resolve())
        # 检查路径是否存在
        if not Path(normalized_path).exists():
            return False
        # 使用 subprocess 执行 explorer.exe
        subprocess.Popen(f'explorer.exe "{normalized_path}"')
        return True
    except Exception:
        return False

def test_mode() -> None:
    """
    测试模式：模拟关闭 C:\\Users\\1\\Desktop 窗口的输出。
    """
    test_path = r"C:\Users\1\Desktop"
    test_title = test_path
    test_hwnd = 12345
    test_inactive_time = 310.0
    
    panel = Panel(
        f'[bold cyan]测试模式[/bold cyan]\n'
        f'模拟关闭窗口路径：{test_path}',
        title='[bold]📋 测试信息[/bold]',
        expand=False
    )
    console.print(panel)
    console.print()
    
    # 模拟关闭窗口的输出
    console.print(f"[bold red]关闭[/bold red] hwnd={test_hwnd} title={test_title!r} 非激活 [cyan]{test_inactive_time:.0f}s[/cyan]")
    console.print(f"  [blue]📂 路径：[/blue]{test_path}")
    console.print(f"  [green]💡 提示：[/green]按下方链接重新打开该文件夹")
    console.print(f"  [bold cyan]按住 Ctrl + 点击打开：[/bold cyan][link={test_path}]{test_path}[/link]")
    console.print()
    
    success_panel = Panel(
        '[bold green]✓ 测试模式完成[/bold green]\n'
        '你可以按住 Ctrl 点击上面的链接来测试打开该文件夹。',
        title='[bold]测试结果[/bold]',
        style='green'
    )
    console.print(success_panel)

def main() -> None:
    p = argparse.ArgumentParser(description='自动关闭长时间未激活的 Explorer 窗口')
    p.add_argument('--threshold', '-t', type=float, default=900.0,
                   help='阈值秒数：超过此时间未激活则关闭（默认900秒=15分钟）')
    p.add_argument('--poll', '-p', type=float, default=60.0,
                   help='轮询间隔（秒），用于更新激活时间和检测需要关闭的窗口')
    p.add_argument('--dry-run', action='store_true', help='仅打印将被关闭的窗口，不实际关闭')
    p.add_argument('--verbose', '-v', action='store_true', help='打印更多调试信息')
    p.add_argument('--test', action='store_true', help='测试模式：模拟关闭窗口的输出')
    args = p.parse_args()

    # 如果是测试模式，直接运行测试并退出
    if args.test:
        test_mode()
        return

    threshold = float(args.threshold)
    poll = float(args.poll)
    dry_run = bool(args.dry_run)

    last_active: Dict[int, float] = {}

    panel = Panel(
        f'阈值: [bold cyan]{threshold:.0f}[/bold cyan]s\n'
        f'轮询: [bold cyan]{poll:.1f}[/bold cyan]s\n'
        f'DRY-RUN: [bold yellow]{dry_run}[/bold yellow]',
        title='[bold]启动配置[/bold]',
        expand=False
    )
    console.print(panel)
    
    warning_panel = Panel(
        f'[bold]正在运行自动关闭Explorer程序，请勿关闭此窗口。[/bold]\n'
        f'自动关闭的时间为：[bold yellow]{int(threshold // 60)}分{int(threshold % 60)}秒[/bold yellow]（{threshold:.0f}秒）',
        title='[bold red]⚠️ 提示[/bold red]',
        style='yellow'
    )
    console.print(warning_panel)
    try:
        while True:
            now = time.time()
            items = enum_explorer_windows()
            current_hwnds = set()
            fg = GetForegroundWindow()

            for hwnd, cls, title in items:
                current_hwnds.add(hwnd)
                if hwnd not in last_active:
                    # 新窗口，初始为当前时间（避免立即被关闭）
                    last_active[hwnd] = now
                    if args.verbose:
                        console.print(f'[green]✓[/green] 发现窗口 hwnd={hwnd} class={cls} title={title!r}')
                # 如果该窗口是当前激活窗口，更新最后激活时间
                if hwnd == fg:
                    last_active[hwnd] = now

            # 清理已经被系统销毁的窗口句柄
            for hwnd in list(last_active.keys()):
                if not IsWindow(hwnd):
                    last_active.pop(hwnd, None)

            # 检查超时并关闭
            for hwnd, last in list(last_active.items()):
                # 跳过当前依然存在但不在当前枚举中的窗口（例如被隐藏），我们依然依据 last_active 决定
                inactive = now - last
                if inactive > threshold:
                    # 获取标题以便日志可读
                    buf = ctypes.create_unicode_buffer(1024)
                    GetWindowText(hwnd, buf, ctypes.sizeof(buf))
                    title = buf.value
                    
                    # 提取路径
                    path = extract_path_from_title(title)
                    
                    if dry_run:
                        if path:
                            console.print(f"[bold yellow][DRY-RUN][/bold yellow] 将关闭 hwnd={hwnd} title={title!r} 非激活 [cyan]{inactive:.0f}s[/cyan]")
                            console.print(f"  [blue]📂 路径：[/blue]{path}")
                            console.print(f"  [green]💡 提示：[/green]按下方链接重新打开该文件夹")
                            console.print(f"  [bold cyan]按住 Ctrl + 点击打开：[/bold cyan][link={path}]{path}[/link]")
                        else:
                            console.print(f"[bold yellow][DRY-RUN][/bold yellow] 将关闭 hwnd={hwnd} title={title!r} 非激活 [cyan]{inactive:.0f}s[/cyan]")
                    else:
                        if path:
                            console.print(f"[bold red]关闭[/bold red] hwnd={hwnd} title={title!r} 非激活 [cyan]{inactive:.0f}s[/cyan]")
                            console.print(f"  [blue]📂 路径：[/blue]{path}")
                            console.print(f"  [green]💡 提示：[/green]按下方链接重新打开该文件夹")
                            console.print(f"  [bold cyan]按住 Ctrl + 点击打开：[/bold cyan][link={path}]{path}[/link]")
                        else:
                            console.print(f"[bold red]关闭[/bold red] hwnd={hwnd} title={title!r} 非激活 [cyan]{inactive:.0f}s[/cyan]")
                        PostMessage(hwnd, WM_CLOSE, 0, 0)
                    # 无论是否实际关闭都从记录中移除，避免重复操作
                    last_active.pop(hwnd, None)

            time.sleep(poll)
    except KeyboardInterrupt:
        console.print('\n[bold red]已终止。[/bold red]')

if __name__ == '__main__':
    main()
