import platform
import subprocess

def installed_printers():
    if platform.system() != "Windows":
        return []
    try:
        import win32print
        flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
        return sorted({item[2] for item in win32print.EnumPrinters(flags)})
    except Exception:
        try:
            result = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Printer | Select-Object -ExpandProperty Name"], capture_output=True, text=True, timeout=10, check=True)
            return sorted(x.strip() for x in result.stdout.splitlines() if x.strip())
        except Exception:
            return []

def print_file(path, printer=None):
    import os
    from pathlib import Path
    p = Path(path)
    if not p.is_file():
        return False, "File not found."
    if platform.system() != "Windows":
        return False, "Printing currently requires Windows."
    try:
        # Windows shell print verb delegates to the associated app/driver; this is not a silent direct-print API.
        os.startfile(str(p.resolve()), "print")
        return True, "Opened Windows print handler. Confirm the selected printer and settings in its dialog."
    except OSError as exc:
        return False, str(exc)
