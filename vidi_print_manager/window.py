from pathlib import Path
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QMainWindow,QWidget,QHBoxLayout,QVBoxLayout,QLabel,QPushButton,QListWidget,QFileDialog,QMessageBox,QComboBox,QSpinBox,QSplitter,QGroupBox,QFormLayout,QStatusBar)
from . import store
from .inbox import FolderWatcher, SUPPORTED
from .image_tools import auto_correct
from .printers import installed_printers, print_file

BASE = Path.home() / 'Documents' / 'Vidi Print Manager'
INBOX = BASE / 'Inbox'
PROCESSED = BASE / 'Processed'

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        INBOX.mkdir(parents=True, exist_ok=True)
        PROCESSED.mkdir(parents=True, exist_ok=True)
        self.setWindowTitle('Vidi Print Manager')
        self.resize(1220, 780)
        self.current = None
        self.corrected = None
        self._build()
        self.watcher = FolderWatcher()
        self.watcher.received.connect(self._incoming)
        self.watcher.start(str(INBOX))
        self.refresh_printers()
        self.load_jobs()
        self.statusBar().showMessage(f'Watching local inbox: {INBOX}')

    def _build(self):
        root=QWidget(); outer=QHBoxLayout(root); split=QSplitter(Qt.Horizontal)
        left=QWidget(); ll=QVBoxLayout(left)
        brand=QLabel('VIDI PRINT MANAGER'); brand.setStyleSheet('font-size:22px;font-weight:700;color:#17365d')
        ll.addWidget(brand); ll.addWidget(QLabel('Incoming documents'))
        self.jobs=QListWidget(); self.jobs.currentRowChanged.connect(self.select_job); ll.addWidget(self.jobs,1)
        add=QPushButton('Add documents'); add.clicked.connect(self.choose_files); ll.addWidget(add)
        ll.addWidget(QLabel(f'WhatsApp Desktop workflow: save received files into this watched folder:\n{INBOX}'))
        right=QWidget(); rl=QVBoxLayout(right)
        self.preview=QLabel('Select an incoming PDF or image'); self.preview.setAlignment(Qt.AlignCenter); self.preview.setMinimumSize(500,420); self.preview.setStyleSheet('background:#eef2f7;border:1px solid #cbd5e1'); rl.addWidget(self.preview,1)
        group=QGroupBox('Print settings'); form=QFormLayout(group)
        self.printer=QComboBox(); refresh=QPushButton('Refresh'); refresh.clicked.connect(self.refresh_printers)
        row=QHBoxLayout(); row.addWidget(self.printer,1); row.addWidget(refresh); form.addRow('Printer',row)
        self.copies=QSpinBox(); self.copies.setRange(1,999); self.copies.setValue(1); form.addRow('Copies',self.copies)
        self.paper=QComboBox(); self.paper.addItems(['Use printer defaults','A4','A3','Letter','Legal']); form.addRow('Paper size',self.paper)
        self.color=QComboBox(); self.color.addItems(['Use driver defaults','Colour','Black & white']); form.addRow('Colour',self.color)
        rl.addWidget(group)
        actions=QHBoxLayout(); crop=QPushButton('Auto crop / straighten'); crop.clicked.connect(self.correct_image); actions.addWidget(crop)
        print_btn=QPushButton('Print selected'); print_btn.clicked.connect(self.print_current); actions.addWidget(print_btn); rl.addLayout(actions)
        split.addWidget(left); split.addWidget(right); split.setSizes([360,860]); outer.addWidget(split); self.setCentralWidget(root); self.setStatusBar(QStatusBar())

    def refresh_printers(self):
        names=installed_printers(); self.printer.clear(); self.printer.addItems(names or ['No Windows printers found'])
        self.statusBar().showMessage(f'{len(names)} installed printer(s) found')

    def choose_files(self):
        paths,_=QFileDialog.getOpenFileNames(self,'Select documents',str(Path.home()),'Documents and images (*.pdf *.png *.jpg *.jpeg *.tif *.tiff *.bmp *.webp)')
        for path in paths: self._incoming(path)

    def _incoming(self,path):
        p=Path(path)
        if p.suffix.lower() not in SUPPORTED or not p.exists(): return
        QTimer.singleShot(900,lambda s=str(p):self._register(s))

    def _register(self,path):
        p=Path(path)
        if not p.exists(): return
        try:
            if p.stat().st_size==0:
                QTimer.singleShot(900,lambda:self._register(path)); return
            store.add(str(p)); self.load_jobs(); self.statusBar().showMessage(f'Received: {p.name}')
        except Exception as exc: self.statusBar().showMessage(f'Could not add file: {exc}')

    def load_jobs(self):
        self.rows=store.all_jobs(); self.jobs.clear()
        for row in self.rows: self.jobs.addItem(f'#{row[0]}  {row[1]}  [{row[3]}]')

    def select_job(self,index):
        if index<0 or index>=len(getattr(self,'rows',[])): return
        row=self.rows[index]; p=Path(row[2]); self.current=p if p.exists() else None; self.corrected=None
        if not self.current: self.preview.setText('Original file is unavailable.'); return
        if p.suffix.lower()=='.pdf': self.preview.setText(f'PDF received:\n{p.name}\n\nOpen it in your PDF viewer to inspect pages.'); return
        pix=QPixmap(str(p)); self.preview.setPixmap(pix.scaled(self.preview.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))

    def correct_image(self):
        if not self.current or self.current.suffix.lower()=='.pdf':
            QMessageBox.information(self,'Image correction','Select an image first.'); return
        out=PROCESSED/(self.current.stem+'_corrected'+self.current.suffix)
        ok,msg=auto_correct(str(self.current),str(out)); self.corrected=out if out.exists() else None
        if self.corrected:
            pix=QPixmap(str(out)); self.preview.setPixmap(pix.scaled(self.preview.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))
        QMessageBox.information(self,'Auto correction',msg+'\nOriginal file remains unchanged.')

    def print_current(self):
        path=self.corrected or self.current
        if not path or not path.exists(): QMessageBox.warning(self,'Print','Select a valid file.'); return
        selected=self.printer.currentText()
        if not selected or selected.startswith('No Windows'): QMessageBox.warning(self,'Print','No installed printer found.'); return
        answer=QMessageBox.question(self,'Confirm print',f'File: {path.name}\nPrinter: {selected}\nCopies requested: {self.copies.value()}\nPaper: {self.paper.currentText()}\nColour: {self.color.currentText()}\n\nThe OS print handler will open. Confirm the driver settings there. Continue?')
        if answer!=QMessageBox.Yes: return
        ok,msg=print_file(str(path),selected); QMessageBox.information(self,'Print',msg)

    def closeEvent(self,event):
        self.watcher.stop(); event.accept()
