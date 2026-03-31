[English](./Readme_en.md)

# 自动关闭文件夹 / Explorer Auto Closer

一个基于 `PySide6` 的 Windows 小工具，用于监控 **文件资源管理器（Explorer）窗口**，并在窗口长时间未激活时自动关闭，减少桌面和任务栏堆积。

---

## ✨ 功能特性

- 自动检测并监控资源管理器窗口
- 超过设定时间未激活后自动关闭窗口
- 可自定义：
  - 非激活阈值（`Threshold`）
  - 轮询间隔（`Poll Interval`）
- 最小化时隐藏到系统托盘
- 双击托盘图标恢复主窗口
- 日志面板显示关闭记录，并支持点击路径打开目录
- 支持深色 / 浅色主题切换
- 自动保存用户设置

---

## 🖥️ 运行环境

- **操作系统**：Windows 10 / 11
- **Python**：`3.13+`
- **GUI 框架**：`PySide6`
- **系统接口**：`pywin32`

> 该项目依赖 Windows Explorer 和 Win32 API，暂不支持 macOS / Linux。

---

## 📦 安装与运行

### 方式一：使用 `uv`（推荐）

```powershell
uv sync
uv run python .\Explorer_Auto_Closer.py
```

### 方式二：使用虚拟环境

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install PySide6==6.6.3 pywin32 nuitka rich
python .\Explorer_Auto_Closer.py
```

---

## 🚀 使用说明

1. 启动程序后，会开始监控文件资源管理器窗口。
2. 设置：
   - `Threshold (s)`：窗口非激活多久后自动关闭
   - `Poll Interval (s)`：轮询检测间隔
3. 点击 **Apply & Save** 可立即保存并生效。
4. 点击右上角关闭按钮时，程序会隐藏到托盘继续运行。
5. 窗口最小化时会自动隐藏到托盘，并弹出提示。
6. 双击托盘图标可恢复主窗口。

---

## 🧱 打包为 EXE

项目当前使用 `Nuitka` 进行打包：

```powershell
uv run nuitka --standalone --onefile --windows-disable-console --windows-icon-from-ico=app.ico --include-data-files=app.ico=app.ico --enable-plugin=pyside6 --assume-yes-for-downloads .\Explorer_Auto_Closer.py
```

如果需要继续生成安装包，可配合 `Inno Setup`：

```powershell
& 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe' .\打包安装包.iss
```

---

## 📁 主要文件说明

- `Explorer_Auto_Closer.py`：主程序入口
- `themes.py`：深色 / 浅色主题样式
- `app.ico`：程序与托盘图标
- `打包.ps1`：一键打包脚本
- `打包安装包.iss`：Inno Setup 安装脚本

---

## ⚠️ 注意事项

- 本工具仅针对 **Windows 文件资源管理器窗口** 生效。
- 若托盘图标未显示，请确认系统托盘未被折叠隐藏。
- 打包时请保留 `app.ico`，否则运行时托盘图标可能无法正常加载。

---

## 📄 License

仅供学习与个人使用。

