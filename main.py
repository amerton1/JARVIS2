import sys
from pathlib import Path
from PySide6.QtWidgets import QApplication
from jarvis.window import JarvisWindow

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("JARVIS Desktop Assistant")
    window = JarvisWindow()
    window.show()
    sys.exit(app.exec())
