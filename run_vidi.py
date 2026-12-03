import sys
from PySide6.QtWidgets import QApplication
from vidi_print_manager.window import MainWindow

def main():
    app = QApplication(sys.argv)
    app.setApplicationName('Vidi Print Manager')
    app.setOrganizationName('Vidi')
    window = MainWindow()
    window.show()
    return app.exec()

if __name__ == '__main__':
    raise SystemExit(main())
