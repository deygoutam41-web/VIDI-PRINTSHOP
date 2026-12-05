from pathlib import Path
from PySide6.QtCore import QObject, Signal
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

SUPPORTED = {'.pdf', '.png', '.jpg', '.jpeg', '.tif', '.tiff', '.bmp', '.webp'}

class _Handler(FileSystemEventHandler):
    def __init__(self, callback):
        self.callback = callback
    def on_created(self, event):
        if not event.is_directory and Path(event.src_path).suffix.lower() in SUPPORTED:
            self.callback(str(event.src_path))
    def on_moved(self, event):
        if not event.is_directory and Path(event.dest_path).suffix.lower() in SUPPORTED:
            self.callback(str(event.dest_path))

class FolderWatcher(QObject):
    received = Signal(str)
    def __init__(self):
        super().__init__()
        self.observer = None
    def start(self, folder, recursive=False):
        self.stop()
        Path(folder).mkdir(parents=True, exist_ok=True)
        self.observer = Observer()
        self.observer.schedule(_Handler(self.received.emit), str(folder), recursive=recursive)
        self.observer.start()
    def stop(self):
        if self.observer:
            self.observer.stop()
            self.observer.join(timeout=3)
            self.observer = None
