[中文说明](./README.md)

# Explorer Auto Closer

A small Windows utility built with `PySide6` that monitors **File Explorer windows** and automatically closes them after they remain inactive for a specified period of time.

---

## ✨ Features

- Detects and monitors Windows File Explorer windows
- Automatically closes inactive Explorer windows after a timeout
- Adjustable settings:
  - `Threshold` for inactivity timeout
  - `Poll Interval` for scan frequency
- Minimizes to the system tray
- Double-click the tray icon to restore the main window
- Log panel with clickable folder paths
- Dark / light theme switching
- Automatically saves user settings

---

## 🖥️ Requirements

- **OS**: Windows 10 / 11
- **Python**: `3.13+`
- **GUI**: `PySide6`
- **Windows integration**: `pywin32`

> This project depends on Windows Explorer and Win32 APIs, so it is Windows-only.

---

## 📦 Install and Run

### Option 1: Using `uv` (recommended)

```powershell
uv sync
uv run python .\Explorer_Auto_Closer.py
```

### Option 2: Using a virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install PySide6==6.6.3 pywin32 nuitka rich
python .\Explorer_Auto_Closer.py
```

---

## 🚀 Usage

1. Start the app to begin monitoring File Explorer windows.
2. Configure:
   - `Threshold (s)`: how long an Explorer window can stay inactive before closing
   - `Poll Interval (s)`: how often the app checks windows
3. Click **Apply & Save** to save and apply changes immediately.
4. Closing the window hides the app to the tray and keeps it running.
5. Minimizing the window also sends it to the tray and shows a notification.
6. Double-click the tray icon to restore the window.

---

## 🧱 Build EXE with Nuitka

```powershell
uv run nuitka --standalone --onefile --windows-disable-console --windows-icon-from-ico=app.ico --include-data-files=app.ico=app.ico --enable-plugin=pyside6 --assume-yes-for-downloads .\Explorer_Auto_Closer.py
```

To build an installer with Inno Setup:

```powershell
& 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe' .\打包安装包.iss
```

---

## 📁 Main Files

- `Explorer_Auto_Closer.py` - main application entry
- `themes.py` - dark and light theme styles
- `app.ico` - application and tray icon
- `打包.ps1` - packaging script
- `打包安装包.iss` - Inno Setup installer script

---

## ⚠️ Notes

- This tool only works with **Windows File Explorer** windows.
- If the tray icon is not visible, check whether it is hidden in the system tray overflow area.
- Keep `app.ico` included when packaging, otherwise the tray icon may not load correctly at runtime.

---

## License

For learning and personal use.
