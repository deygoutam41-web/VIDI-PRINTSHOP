"""Native Windows printing for Vidi Print Manager.

Uses Qt's QPrinter/QPrintDialog and Windows printer drivers. PDFs are rendered
page-by-page with PyMuPDF; images are sent through the same painter pipeline.
No shell 'print' verb is used, so the selected printer and requested settings
are applied to the actual print job.
"""
from pathlib import Path
from PIL import Image as PILImage
import fitz

from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage, QPainter, QPageLayout, QPageSize, QMarginsF
from PySide6.QtPrintSupport import QPrinter, QPrinterInfo, QPrintDialog
from PySide6.QtWidgets import QDialog


PAPER_SIZES = {
    "A4": QPageSize.PageSizeId.A4,
    "A3": QPageSize.PageSizeId.A3,
    "A5": QPageSize.PageSizeId.A5,
    "Letter": QPageSize.PageSizeId.Letter,
    "Legal": QPageSize.PageSizeId.Legal,
}


def _load_pages(path: Path, dpi: int):
    """Yield (QImage, physical_width_mm, physical_height_mm) per source page."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        with fitz.open(path) as document:
            if document.is_encrypted:
                raise ValueError("This PDF is password protected.")
            for page in document:
                pix = page.get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72), alpha=False)
                image = QImage(
                    pix.samples, pix.width, pix.height, pix.stride,
                    QImage.Format.Format_RGB888,
                ).copy()
                yield image, page.rect.width * 25.4 / 72, page.rect.height * 25.4 / 72
        return

    image = QImage(str(path))
    if image.isNull():
        raise ValueError("The selected image could not be decoded.")
    try:
        with PILImage.open(path) as source:
            raw_dpi = source.info.get("dpi", (300, 300))
            xdpi = float(raw_dpi[0] or 300)
            ydpi = float(raw_dpi[1] or xdpi)
            if not 30 <= xdpi <= 2400:
                xdpi = 300
            if not 30 <= ydpi <= 2400:
                ydpi = 300
    except Exception:
        xdpi = ydpi = 300
    yield image, image.width() * 25.4 / xdpi, image.height() * 25.4 / ydpi


def _destination_rect(image, page_rect, scaling, physical_mm, dpi):
    page = QRectF(page_rect)
    if image.isNull() or page.isEmpty():
        raise ValueError("The printer returned an invalid printable page area.")
    if scaling == "Actual size":
        width = physical_mm[0] / 25.4 * dpi
        height = physical_mm[1] / 25.4 * dpi
        factor = 1.0
    else:
        sx = page.width() / image.width()
        sy = page.height() / image.height()
        factor = min(sx, sy) if scaling == "Fit to page" else max(sx, sy)
        width = image.width() * factor
        height = image.height() * factor
    return QRectF(
        page.x() + (page.width() - width) / 2,
        page.y() + (page.height() - height) / 2,
        width, height,
    )


def print_document(
    path,
    printer_name,
    *,
    copies=1,
    paper="Use printer default",
    orientation="Portrait",
    colour="Printer default",
    scaling="Fit to page",
    first_page=1,
    last_page=None,
    parent=None,
    show_dialog=True,
):
    """Print a PDF/image through the named Windows printer.

    The native print dialog is shown by default so driver-specific media,
    tray, duplex and quality options remain available to the operator.
    Returns (success, message); it never reports success before painter.end().
    """
    source = Path(path)
    if not source.is_file():
        return False, "Selected file no longer exists."
    if not printer_name or printer_name.startswith("No Windows"):
        return False, "Select an installed Windows printer."
    if not 1 <= int(copies) <= 999:
        return False, "Copies must be between 1 and 999."

    try:
        available = {info.printerName(): info for info in QPrinterInfo.availablePrinters()}
        info = available.get(printer_name)
        if info is None or info.isNull():
            return False, f"Printer is not currently installed or available: {printer_name}"

        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setPrinterName(printer_name)
        if not printer.isValid():
            return False, f"Windows could not open printer: {printer_name}"

        if paper in PAPER_SIZES:
            size = QPageSize(PAPER_SIZES[paper])
            orient = (QPageLayout.Orientation.Landscape
                      if orientation.lower().startswith("land") else
                      QPageLayout.Orientation.Portrait)
            layout = QPageLayout(size, orient, QMarginsF(5, 5, 5, 5),
                                 QPageLayout.Unit.Millimeter)
            if not printer.setPageLayout(layout):
                return False, f"The printer driver rejected paper size {paper}."

        if colour == "Colour":
            printer.setColorMode(QPrinter.ColorMode.Color)
        elif colour == "Black & White":
            printer.setColorMode(QPrinter.ColorMode.GrayScale)
        printer.setCopyCount(int(copies))
        printer.setCollateCopies(True)
        printer.setDocName(source.name)

        if show_dialog:
            dialog = QPrintDialog(printer, parent)
            dialog.setWindowTitle(f"Print — {source.name}")
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return False, "Printing cancelled."
            # Keep the explicitly selected printer; the dialog may allow
            # changing driver properties and media settings.
            if printer.printerName() != printer_name:
                return False, "Printer selection changed in the dialog. Select the intended printer and retry."

        dpi = max(72, min(int(printer.resolution()), 600))
        pages = list(_load_pages(source, dpi))
        if not pages:
            return False, "The selected file contains no printable pages."
        if source.suffix.lower() == ".pdf":
            first = max(1, int(first_page))
            last = len(pages) if last_page is None else int(last_page)
            if first > last or last > len(pages):
                return False, f"Invalid PDF page range. This file has {len(pages)} pages."
            pages = pages[first - 1:last]
        else:
            pages = pages[:1]

        requested_copies = max(1, int(printer.copyCount()))
        driver_copies = printer.supportsMultipleCopies()
        if not driver_copies:
            printer.setCopyCount(1)
        painter = QPainter()
        if not painter.begin(printer):
            return False, "Windows could not start the print job. Check the printer queue and driver."

        try:
            page_rect = printer.pageRect(QPrinter.Unit.DevicePixel)
            total = len(pages) * (1 if driver_copies else int(copies))
            done = 0
            repeat = 1 if driver_copies else requested_copies
            for _copy in range(repeat):
                for image, width_mm, height_mm in pages:
                    target = _destination_rect(
                        image, page_rect, scaling, (width_mm, height_mm), dpi
                    )
                    painter.drawImage(target, image)
                    done += 1
                    if done < total and not printer.newPage():
                        raise RuntimeError("The printer driver could not start the next page.")
        finally:
            ended = painter.end()

        if not ended:
            return False, "The print engine failed while finalizing the job. Check the Windows print queue."
        return True, (
            f"Print job submitted to {printer_name}. "
            f"{len(pages)} page(s), {requested_copies} copy/copies. "
            "Confirm completion in the Windows printer queue."
        )
    except Exception as exc:
        return False, f"Printing failed: {type(exc).__name__}: {exc}"
