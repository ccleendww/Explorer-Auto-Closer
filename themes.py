# themes.py

DARK_THEME = """
    QMainWindow, QWidget { background-color: #000000; color: #FFFFFF; font-family: Consolas; }
    QPlainTextEdit { background-color: #000000; color: #FFFFFF; border: 1px solid #333333; font-size: 10pt; }
    QLabel { color: #FFFFFF; background-color: transparent; }
    QSpinBox { background-color: #111111; color: #FFFFFF; border: 1px solid #555555; padding: 2px; }
    QPushButton { background-color: #111111; color: #FFFFFF; border: 1px solid #555555; padding: 5px 15px; }
    QPushButton:hover { background-color: #333333; }
    QPushButton:pressed { background-color: #555555; }
    QMenuBar, QMenu { background-color: #000000; color: #FFFFFF; border: 1px solid #333333; }
    QMenuBar::item:selected { background-color: #333333; }
    QStatusBar { color: #FFFFFF; background-color: #000000;
    QTextBrowser { background-color: #000000; color: #FFFFFF; border: 1px solid #333333; font-size: 10pt; }
    QTextBrowser a { color: #88CCFF; } /* 深色模式下的柔和亮蓝色链接 */


     }
"""

LIGHT_THEME = """
    QMainWindow, QWidget { background-color: #FFFFFF; color: #000000; font-family: Consolas; }
    QPlainTextEdit { background-color: #FFFFFF; color: #000000; border: 1px solid #CCCCCC; font-size: 10pt; }
    QLabel { color: #000000; background-color: transparent; }
    QSpinBox { background-color: #EEEEEE; color: #000000; border: 1px solid #AAAAAA; padding: 2px; }
    QPushButton { background-color: #EEEEEE; color: #000000; border: 1px solid #AAAAAA; padding: 5px 15px; }
    QPushButton:hover { background-color: #CCCCCC; }
    QPushButton:pressed { background-color: #AAAAAA; }
    QMenuBar, QMenu { background-color: #FFFFFF; color: #000000; border: 1px solid #CCCCCC; }
    QMenuBar::item:selected { background-color: #CCCCCC; }
    QStatusBar { color: #000000; background-color: #FFFFFF; 
    QTextBrowser { background-color: #FFFFFF; color: #000000; border: 1px solid #CCCCCC; font-size: 10pt; }
QTextBrowser a { color: #0055CC; } /* 浅色模式下的经典深蓝色链接 */
    }
"""