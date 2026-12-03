import sys
from PySide6.QtWidgets import QApplication
from .window import MainWindow

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("Vidi Print Manager")
    window = MainWindow()
    window.show()
    raise SystemExit(app.exec())
