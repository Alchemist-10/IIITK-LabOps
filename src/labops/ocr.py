"""Bounded local OCR. Original PDFs never leave the ingestion host for recognition."""
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic


def recognize_pages(data, page_numbers):
    render, recognize = shutil.which("pdftoppm"), shutil.which("tesseract")
    if not render or not recognize:
        raise ValueError("Scanned PDF support needs Poppler (pdftoppm) and Tesseract with English data on the server.")
    if len(page_numbers) > 20:
        raise ValueError("Split scanned PDFs into batches of at most 20 image-only pages.")
    deadline = monotonic() + 90

    def run(args, cwd, collect=False):
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise ValueError("OCR ran out of time. Split the PDF into smaller files.")
        try:
            return subprocess.run(args, cwd=cwd, check=True, timeout=min(12, remaining),
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE if collect else subprocess.DEVNULL,
                stderr=subprocess.DEVNULL).stdout
        except subprocess.TimeoutExpired as exc:
            raise ValueError("OCR ran out of time. Split the PDF into smaller files.") from exc
        except (subprocess.CalledProcessError, OSError) as exc:
            raise ValueError("The server could not read this scan. Upload a clean or searchable copy.") from exc

    with TemporaryDirectory(prefix="labops-ocr-") as folder:
        Path(folder, "scan.pdf").write_bytes(data)
        result = {}
        for number in page_numbers:
            page = str(number)
            run([render, "-f", page, "-l", page, "-scale-to", "2200", "-gray", "-png",
                "-singlefile", "scan.pdf", "page"], folder)
            result[number] = run([recognize, "page.png", "stdout", "-l", "eng"], folder, collect=True).decode("utf-8").strip()
        return result
