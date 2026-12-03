from pathlib import Path
import json
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap, QAction
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton,
    QListWidget, QFileDialog, QMessageBox, QComboBox, QSpinBox, QSplitter,
    QGroupBox, QFormLayout, QStatusBar, QFrame, QSlider, QCheckBox,
    QStackedWidget, QScrollArea, QLineEdit, QDoubleSpinBox
)
from . import store
from .inbox import FolderWatcher, SUPPORTED
from .image_tools import auto_correct, enhance_image
from .printers import installed_printers, print_file

BASE = Path.home() / "Documents" / "Vidi Print Manager"
INBOX = BASE / "Inbox"
PROCESSED = BASE / "Processed"
SETTINGS_FILE = BASE / "settings.json"

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        INBOX.mkdir(parents=True, exist_ok=True)
        PROCESSED.mkdir(parents=True, exist_ok=True)
        self.setWindowTitle("Vidi Print Manager")
        self.resize(1600, 900)
        self.setMinimumSize(1200, 720)
        self.current = None
        self.corrected = None
        self.rows = []
        self.pdf_page_index = 0
        self.pdf_page_count = 0
        self.active_image = None
        self.settings = self._load_settings()
        self._build()
        self.watcher = FolderWatcher()
        self.watcher.received.connect(self._incoming)
        self.watcher.start(str(INBOX))
        self.refresh_printers()
        self.load_jobs()
        self.statusBar().showMessage(f"Watching local inbox: {INBOX}")

    def _button(self, text, primary=False):
        b = QPushButton(text)
        b.setCursor(Qt.PointingHandCursor)
        b.setMinimumHeight(34)
        if primary:
            b.setStyleSheet("QPushButton{background:#169b62;color:white;border:0;border-radius:5px;padding:7px 14px;font-weight:600} QPushButton:hover{background:#128451}")
        return b

    def _build(self):
        self.setStyleSheet("""
            QMainWindow{background:#f2f5fb}
            QWidget{font-family:Segoe UI;font-size:13px;color:#17233d}
            QListWidget{background:white;border:1px solid #e1e7f0;border-radius:8px;padding:5px}
            QListWidget::item{padding:10px 7px;border-bottom:1px solid #edf0f5}
            QListWidget::item:selected{background:#e7efff;color:#2349a0;border:1px solid #b9ccff;border-radius:6px}
            QComboBox,QSpinBox{background:white;border:1px solid #cbd5e1;border-radius:5px;padding:7px}
            QGroupBox{font-weight:600;border:1px solid #dce3ed;border-radius:8px;margin-top:10px;padding:10px;background:#f8faff}
            QGroupBox::title{subcontrol-origin:margin;left:10px;padding:0 4px}
            QSlider::groove:horizontal{height:5px;background:#d6dfeb;border-radius:2px}
            QSlider::handle:horizontal{background:#368bd4;width:15px;margin:-5px 0;border-radius:7px}
        """)
        root = QWidget()
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)

        # Left navigation rail
        nav = QFrame()
        nav.setFixedWidth(220)
        nav.setStyleSheet("background:#111d36;color:white")
        nl = QVBoxLayout(nav)
        nl.setContentsMargins(12,18,12,14)
        logo = QLabel("▣  Vidi Print")
        logo.setStyleSheet("color:white;font-size:23px;font-weight:700;padding:8px")
        nl.addWidget(logo)
        shop = QLabel("MY PRINT SHOP")
        shop.setStyleSheet("color:#aab8d0;padding:4px 10px 18px")
        nl.addWidget(shop)
        for text, section in [("⌂   Dashboard","Dashboard"),("▣   New Print Jobs","New Print Jobs"),("◷   Print History","Print History"),("♙   Customers","Customers"),("▤   Printer Settings","Printer Settings"),("⚙   Application Settings","Application Settings")]:
            b = self._button(text)
            b.setStyleSheet("QPushButton{text-align:left;color:#e4eaf5;background:transparent;border:0;padding:10px;border-radius:5px} QPushButton:hover{background:#253654}")
            b.clicked.connect(lambda checked=False, name=section: self.open_section(name))
            nl.addWidget(b)
        nl.addStretch(1)
        self.connection = QLabel("●  Local inbox monitoring")
        self.connection.setStyleSheet("color:#69e0a8;background:#173c3b;padding:10px;border-radius:5px")
        nl.addWidget(self.connection)
        nl.addWidget(QLabel("WhatsApp QR/API connection: not connected"))
        outer.addWidget(nav)

        # Main multi-column workspace
        work = QWidget()
        wl = QVBoxLayout(work)
        wl.setContentsMargins(14,12,14,12)
        wl.setSpacing(10)
        header = QHBoxLayout()
        title = QLabel("New Print Jobs")
        title.setStyleSheet("font-size:21px;font-weight:700")
        header.addWidget(title)
        header.addStretch(1)
        self.job_count = QLabel("0 received")
        self.job_count.setStyleSheet("color:#64748b")
        header.addWidget(self.job_count)
        self.printer_status = QLabel("Printer: checking...")
        self.printer_status.setStyleSheet("color:#16875b;padding:0 8px")
        header.addWidget(self.printer_status)
        scan = self._button("Scan")
        scan.clicked.connect(self.scan_notice)
        header.addWidget(scan)
        add = self._button("+ Add file", True)
        add.clicked.connect(self.choose_files)
        header.addWidget(add)
        wl.addLayout(header)

        columns = QSplitter(Qt.Horizontal)
        columns.setChildrenCollapsible(False)

        # Incoming sources / chat list
        source_panel = QWidget()
        source_panel.setMinimumWidth(180)
        sl = QVBoxLayout(source_panel)
        sl.setContentsMargins(0,0,5,0)
        sl.addWidget(QLabel("<b>Chats / Sources</b>"))
        self.sources = QListWidget()
        self.sources.addItem("WhatsApp downloads")
        self.sources.addItem("Manual file imports")
        self.sources.setCurrentRow(0)
        sl.addWidget(self.sources,1)
        sl.addWidget(QLabel("Watched folder"))
        folder = QLabel(str(INBOX))
        folder.setWordWrap(True)
        folder.setStyleSheet("color:#64748b;font-size:11px;background:white;padding:8px;border-radius:5px")
        sl.addWidget(folder)
        columns.addWidget(source_panel)

        # Job/file list
        file_panel = QWidget()
        file_panel.setMinimumWidth(210)
        fl = QVBoxLayout(file_panel)
        fl.setContentsMargins(5,0,5,0)
        fl.addWidget(QLabel("<b>Incoming Documents</b>"))
        self.jobs = QListWidget()
        self.jobs.currentRowChanged.connect(self.select_job)
        fl.addWidget(self.jobs,1)
        refresh = self._button("↻ Refresh list")
        refresh.clicked.connect(self.load_jobs)
        fl.addWidget(refresh)
        columns.addWidget(file_panel)

        # Preview and crop workspace
        preview_panel = QWidget()
        preview_panel.setMinimumWidth(360)
        pl = QVBoxLayout(preview_panel)
        pl.setContentsMargins(5,0,5,0)
        preview_header = QHBoxLayout()
        preview_header.addWidget(QLabel("<b>Document Preview & Crop</b>"))
        preview_header.addStretch(1)
        self.file_info = QLabel("No file selected")
        self.file_info.setStyleSheet("color:#64748b")
        preview_header.addWidget(self.file_info)
        pl.addLayout(preview_header)
        self.preview = QLabel("Incoming document preview\n\nAdd a file or save a WhatsApp attachment into the watched folder.")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumSize(340,420)
        self.preview.setStyleSheet("background:#e4e8ef;border:1px solid #d1d9e5;border-radius:8px;color:#64748b")
        pl.addWidget(self.preview,1)
        pdf_nav = QHBoxLayout()
        self.pdf_prev = self._button("Previous page")
        self.pdf_prev.clicked.connect(lambda: self.change_pdf_page(-1))
        pdf_nav.addWidget(self.pdf_prev)
        self.pdf_page_label = QLabel("PDF page: —")
        self.pdf_page_label.setAlignment(Qt.AlignCenter)
        pdf_nav.addWidget(self.pdf_page_label,1)
        self.pdf_next = self._button("Next page")
        self.pdf_next.clicked.connect(lambda: self.change_pdf_page(1))
        pdf_nav.addWidget(self.pdf_next)
        pl.addLayout(pdf_nav)
        self.crop_message = QLabel("Auto crop is available for image files. Inspect the result before printing.")
        self.crop_message.setWordWrap(True)
        self.crop_message.setStyleSheet("color:#64748b")
        pl.addWidget(self.crop_message)
        crop_row = QHBoxLayout()
        auto = self._button("✧ Auto crop / straighten")
        auto.clicked.connect(lambda: self.correct_image("document"))
        crop_row.addWidget(auto)
        card_crop = self._button("ID card auto crop")
        card_crop.clicked.connect(lambda: self.correct_image("card"))
        crop_row.addWidget(card_crop)
        rotate_left = self._button("↶ Rotate")
        rotate_left.clicked.connect(lambda: self.rotate_image(-90))
        crop_row.addWidget(rotate_left)
        rotate_right = self._button("Rotate ↷")
        rotate_right.clicked.connect(lambda: self.rotate_image(90))
        crop_row.addWidget(rotate_right)
        pl.addLayout(crop_row)
        columns.addWidget(preview_panel)

        # Print options panel
        options_panel = QWidget()
        options_panel.setMinimumWidth(230)
        ol = QVBoxLayout(options_panel)
        ol.setContentsMargins(5,0,0,0)
        ol.addWidget(QLabel("<b>Print Settings</b>"))
        printer_group = QGroupBox("Printer")
        pf = QFormLayout(printer_group)
        self.printer = QComboBox()
        pf.addRow("Device", self.printer)
        refresh_p = self._button("Refresh printers")
        refresh_p.clicked.connect(self.refresh_printers)
        pf.addRow(refresh_p)
        ol.addWidget(printer_group)
        doc_group = QGroupBox("Document")
        df = QFormLayout(doc_group)
        self.paper = QComboBox()
        self.paper.addItems(["Use printer default","A4","A3","A5","Letter","Legal","Custom"])
        df.addRow("Paper size",self.paper)
        self.mode = QComboBox()
        self.mode.addItems(["Printer default","Colour","Black & White"])
        df.addRow("Print in",self.mode)
        self.fit = QComboBox()
        self.fit.addItems(["Fit to page","Actual size","Fill page"])
        df.addRow("Scaling",self.fit)
        self.copies = QSpinBox()
        self.copies.setRange(1,999)
        self.copies.setValue(1)
        df.addRow("Print copies",self.copies)
        self.page_from = QSpinBox(); self.page_from.setRange(1,99999); self.page_from.setValue(1)
        df.addRow("PDF first page",self.page_from)
        self.page_to = QSpinBox(); self.page_to.setRange(1,99999); self.page_to.setValue(1)
        df.addRow("PDF last page",self.page_to)
        ol.addWidget(doc_group)
        image_group = QGroupBox("Image Enhancement")
        ef = QFormLayout(image_group)
        self.brightness = QSlider(Qt.Horizontal); self.brightness.setRange(-100,100); self.brightness.setValue(0)
        ef.addRow("Brightness",self.brightness)
        self.sharpness = QSlider(Qt.Horizontal); self.sharpness.setRange(0,100); self.sharpness.setValue(0)
        ef.addRow("Sharpness",self.sharpness)
        self.enhance = QCheckBox("Automatic enhancement")
        ef.addRow(self.enhance)
        apply_enhance = self._button("Apply enhancement")
        apply_enhance.clicked.connect(self.apply_enhancement)
        ef.addRow(apply_enhance)
        self.brightness.sliderReleased.connect(self.apply_enhancement)
        self.sharpness.sliderReleased.connect(self.apply_enhancement)
        self.enhance.toggled.connect(lambda checked: self.apply_enhancement() if self.current and self.current.suffix.lower() != ".pdf" else None)
        ol.addWidget(image_group)
        ol.addStretch(1)
        self.print_button = self._button("▣   PRINT", True)
        self.print_button.setMinimumHeight(48)
        self.print_button.clicked.connect(self.print_current)
        ol.addWidget(self.print_button)
        columns.addWidget(options_panel)
        columns.setSizes([190,245,560,290])
        wl.addWidget(columns,1)
        self.main_work = work
        self.settings_page = self._build_settings_page()
        self.pages = QStackedWidget()
        self.pages.addWidget(work)
        self.pages.addWidget(self.settings_page)
        outer.addWidget(self.pages,1)
        self.setCentralWidget(root)
        self.setStatusBar(QStatusBar())

        menu = self.menuBar().addMenu("File")
        open_action = QAction("Add files",self)
        open_action.triggered.connect(self.choose_files)
        menu.addAction(open_action)

    def open_section(self, section):
        if section == "New Print Jobs":
            self.statusBar().showMessage("New Print Jobs workspace")
            return
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser
        dialog = QDialog(self)
        dialog.setWindowTitle(section)
        dialog.resize(560, 420)
        layout = QVBoxLayout(dialog)
        heading = QLabel(section)
        heading.setStyleSheet("font-size:20px;font-weight:700")
        layout.addWidget(heading)
        view = QTextBrowser()
        if section == "Dashboard":
            total = len(self.rows)
            pdfs = sum(1 for r in self.rows if str(r[1]).lower().endswith(".pdf"))
            images = total - pdfs
            view.setHtml(f"<h3>Print shop overview</h3><p><b>Received jobs:</b> {total}</p><p><b>PDF files:</b> {pdfs}</p><p><b>Image files:</b> {images}</p><p><b>Installed printers detected:</b> {self.printer.count()}</p><p><b>Inbox:</b> {INBOX}</p>")
        elif section == "Print History":
            lines = ["<h3>Recent received documents</h3><ul>"]
            for row in self.rows:
                lines.append(f"<li><b>{row[1]}</b> — {row[3]} — {row[4]}</li>")
            lines.append("</ul>")
            view.setHtml("".join(lines) if self.rows else "<p>No print jobs have been received yet.</p>")
        elif section == "Customers":
            view.setHtml("<h3>Customer records</h3><p>Customer contact records are not stored in this version. Incoming documents are currently grouped by source folder, not WhatsApp customer conversation.</p>")
        elif section == "Printer Settings":
            names = installed_printers()
            view.setHtml("<h3>Windows printers</h3><ul>" + "".join(f"<li>{name}</li>" for name in names) + "</ul><p>Paper size, colour and copies are currently confirmed in the printer driver's own dialog. Direct per-job driver control is still under development.</p>")
        elif section == "Application Settings":
            view.setHtml(f"<h3>Local storage</h3><p><b>Inbox:</b> {INBOX}</p><p><b>Processed images:</b> {PROCESSED}</p><p><b>Database:</b> {store.DB}</p><p>WhatsApp Cloud API has not been connected yet.</p>")
        layout.addWidget(view,1)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.exec()

    def scan_notice(self):
        QMessageBox.information(self,"Scanner","Scanner integration is not connected in this build. Use Add file to import a scan. TWAIN/WIA scanner support is planned.")

    def refresh_printers(self):
        names = installed_printers()
        self.printer.clear()
        self.printer.addItems(names or ["No Windows printers found"])
        self.printer_status.setText(f"Printer: {len(names)} detected")
        self.statusBar().showMessage(f"{len(names)} Windows printer(s) detected")

    def choose_files(self):
        paths,_ = QFileDialog.getOpenFileNames(self,"Select documents",str(Path.home()),"Documents and images (*.pdf *.png *.jpg *.jpeg *.tif *.tiff *.bmp *.webp)")
        for path in paths:
            self._incoming(path)

    def _incoming(self,path):
        p = Path(path)
        if p.suffix.lower() not in SUPPORTED or not p.exists():
            return
        QTimer.singleShot(900,lambda s=str(p):self._register(s))

    def _register(self,path):
        p = Path(path)
        if not p.exists():
            return
        try:
            if p.stat().st_size == 0:
                QTimer.singleShot(900,lambda:self._register(path))
                return
            store.add(str(p))
            self.load_jobs()
            self.statusBar().showMessage(f"Received: {p.name}")
        except Exception as exc:
            self.statusBar().showMessage(f"Could not add file: {exc}")

    def load_jobs(self):
        self.rows = store.all_jobs()
        self.jobs.clear()
        for row in self.rows:
            self.jobs.addItem(f"#{row[0]}   {row[1]}\n{row[3]}  •  {row[4]}")
        self.job_count.setText(f"{len(self.rows)} received")
        if self.rows and self.jobs.currentRow() < 0:
            self.jobs.setCurrentRow(0)

    def select_job(self,index):
        if index < 0 or index >= len(self.rows):
            return
        row = self.rows[index]
        p = Path(row[2])
        self.current = p if p.exists() else None
        self.corrected = None
        self.active_image = p if p.suffix.lower() != ".pdf" else None
        self.file_info.setText(p.name)
        if not self.current:
            self.preview.setText("Original file is unavailable.")
            return
        if p.suffix.lower() == ".pdf":
            self.pdf_page_index = 0
            self.show_pdf_page()
        else:
            self.pdf_page_count = 0
            self.pdf_page_label.setText("PDF page: —")
            self.pdf_prev.setEnabled(False)
            self.pdf_next.setEnabled(False)
            self.page_from.setEnabled(False)
            self.page_to.setEnabled(False)
            self.show_image(p)

    def show_pdf_page(self):
        """Render one PDF page for preview; leave the original PDF untouched."""
        if not self.current or self.current.suffix.lower() != ".pdf":
            return
        try:
            import fitz
            with fitz.open(str(self.current)) as document:
                self.pdf_page_count = len(document)
                if not self.pdf_page_count:
                    self.preview.setText("This PDF contains no pages.")
                    return
                self.pdf_page_index = max(0, min(self.pdf_page_index, self.pdf_page_count - 1))
                page = document.load_page(self.pdf_page_index)
                pix = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False)
                image = QPixmap()
                image.loadFromData(pix.tobytes("png"), "PNG")
                self.preview.setPixmap(image.scaled(self.preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
                self.preview.setText("")
            self.pdf_page_label.setText(f"Page {self.pdf_page_index + 1} of {self.pdf_page_count}")
            self.pdf_prev.setEnabled(self.pdf_page_index > 0)
            self.pdf_next.setEnabled(self.pdf_page_index < self.pdf_page_count - 1)
            self.page_from.setEnabled(True)
            self.page_to.setEnabled(True)
            self.page_from.setMaximum(self.pdf_page_count)
            self.page_to.setMaximum(self.pdf_page_count)
            self.page_from.setValue(min(self.page_from.value(), self.pdf_page_count))
            self.page_to.setValue(self.pdf_page_count)
            self.crop_message.setText(f"PDF preview ready. {self.pdf_page_count} page(s). Choose a page range in Print Settings.")
        except Exception as exc:
            self.preview.setPixmap(QPixmap())
            self.preview.setText(f"Could not render PDF preview.\\n{exc}")
            self.pdf_page_label.setText("PDF preview unavailable")

    def change_pdf_page(self, step):
        if self.pdf_page_count:
            self.pdf_page_index = max(0, min(self.pdf_page_index + step, self.pdf_page_count - 1))
            self.show_pdf_page()

    def show_image(self,path):
        pix = QPixmap(str(path))
        if pix.isNull():
            self.preview.setText("Could not preview this image.")
            return
        self.preview.setPixmap(pix.scaled(self.preview.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))
        self.preview.setText("")

    def correct_image(self, mode="document"):
        if not self.current or self.current.suffix.lower() == ".pdf":
            QMessageBox.information(self,"Image correction","Select an image file first.")
            return
        suffix = "_idcard_corrected" if mode == "card" else "_document_corrected"
        out = PROCESSED / (self.current.stem + suffix + ".jpg")
        ok,msg = auto_correct(str(self.current),str(out),mode=mode)
        if ok and out.exists():
            self.corrected = out
            self.active_image = out
            self.show_image(out)
        self.crop_message.setText(msg + " Original file remains unchanged.")

    def apply_enhancement(self):
        if not self.current or self.current.suffix.lower() == ".pdf":
            return
        source = self.corrected or self.current
        out = PROCESSED / (self.current.stem + "_enhanced.jpg")
        ok,msg = enhance_image(str(source),str(out),self.brightness.value(),self.sharpness.value(),self.enhance.isChecked())
        if ok and out.exists():
            self.corrected = out
            self.active_image = out
            self.show_image(out)
        self.crop_message.setText(msg + " Original file remains unchanged.")

    def rotate_image(self,degrees):
        if not self.current or self.current.suffix.lower() == ".pdf":
            QMessageBox.information(self,"Rotate","Select an image file first.")
            return
        from PIL import Image
        source = self.corrected or self.current
        try:
            with Image.open(source) as im:
                rotated = im.rotate(degrees,expand=True)
                out = PROCESSED / (self.current.stem + "_rotated" + str(degrees) + self.current.suffix)
                rotated.save(out)
            self.corrected = out
            self.show_image(out)
            self.crop_message.setText(f"Rotated {degrees} degrees. Original file remains unchanged.")
        except Exception as exc:
            QMessageBox.warning(self,"Rotate",str(exc))

    def print_current(self):
        path = self.corrected or self.current
        if not path or not path.exists():
            QMessageBox.warning(self,"Print","Select a valid file first.")
            return
        selected = self.printer.currentText()
        if not selected or selected.startswith("No Windows"):
            QMessageBox.warning(self,"Print","No installed printer found.")
            return
        print_path = path
        page_range = "all pages"
        if path.suffix.lower() == ".pdf":
            try:
                import fitz
                first = self.page_from.value()
                last = self.page_to.value()
                with fitz.open(str(path)) as source:
                    if first < 1 or last < first or last > len(source):
                        QMessageBox.warning(self,"PDF page range",f"Enter a valid page range from 1 to {len(source)}.")
                        return
                    selected_pdf = fitz.open()
                    selected_pdf.insert_pdf(source, from_page=first - 1, to_page=last - 1)
                    print_path = PROCESSED / f"{path.stem}_pages_{first}-{last}.pdf"
                    selected_pdf.save(str(print_path))
                    selected_pdf.close()
                page_range = f"{first} to {last}"
            except Exception as exc:
                QMessageBox.warning(self,"PDF preparation",f"Could not prepare selected PDF pages: {exc}")
                return
        answer = QMessageBox.question(self,"Confirm printing",f"File: {path.name}\\nPrinter selected: {selected}\\nCopies: {self.copies.value()}\\nPaper: {self.paper.currentText()}\\nMode: {self.mode.currentText()}\\nPDF pages: {page_range}\\n\\nThe Windows print handler will open. Confirm printer, paper and copy settings in its dialog. Continue?")
        if answer != QMessageBox.Yes:
            return
        ok,msg = print_file(str(print_path),selected)
        QMessageBox.information(self,"Print",msg)

    def closeEvent(self,event):
        self.watcher.stop()
        event.accept()
