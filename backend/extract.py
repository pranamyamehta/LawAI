"""One-shot local parser. Only structured untrusted data crosses stdout."""

import csv
import json
import os
import subprocess
import sys
from email import policy
from email.parser import BytesParser
from html.parser import HTMLParser
from io import BytesIO, StringIO
from zipfile import BadZipFile, ZipFile

import pypdfium2 as pdf
from defusedxml.ElementTree import fromstring
from openpyxl import load_workbook
from PIL import Image, ImageOps

MAX_PIXELS = 16_000_000
UNCLEAR = "ILLEGIBLE / INCOMPLETE – Requisition Clear Copy"


def segment(ref, text, method="native"):
    text = text.strip()
    unclear = not text or "\ufffd" in text or "\x00" in text
    return {
        "reference": ref,
        "method": method,
        "text": UNCLEAR if unclear else text,
        "status": "ILLEGIBLE" if unclear else "UNVERIFIED",
    }


def ocr(image, ref):
    if image.width * image.height > MAX_PIXELS:
        raise ValueError
    stream = BytesIO()
    ImageOps.exif_transpose(image).convert("RGB").save(stream, "PNG")
    result = subprocess.run(
        [
            os.environ.get("LAWAI_OCR_EXE", "tesseract"),
            "stdin",
            "stdout",
            "-l",
            "eng",
            "--psm",
            "6",
            "tsv",
        ],
        input=stream.getvalue(),
        capture_output=True,
        check=True,
        timeout=12,
    )
    words = []
    rows = csv.DictReader(
        StringIO(result.stdout.decode()), delimiter="\t", quoting=csv.QUOTE_NONE
    )
    for row in rows:
        if row["level"] != "5" or not row["text"].strip():
            continue
        if float(row["conf"]) < 80:
            return segment(ref, "", "ocr")
        words.append(row["text"])
    return segment(ref, " ".join(words), "ocr")


def image_part(data, ref, expected=None):
    with Image.open(BytesIO(data), formats=["PNG", "JPEG"]) as image:
        if expected and image.format != expected:
            raise ValueError
        if getattr(image, "n_frames", 1) != 1:
            raise ValueError
        return ocr(image, ref)


def pages(data):
    if not data.startswith(b"%PDF-"):
        raise ValueError
    with pdf.PdfDocument(data) as doc:
        if not 1 <= len(doc) <= 50:
            raise ValueError
        for index in range(len(doc)):
            page = doc[index]
            ref = f"Page {index + 1}"
            text = page.get_textpage().get_text_bounded()
            if text.strip():
                yield segment(ref, text)
            # Also review raster content on pages with digital headers.
            if not text.strip() or any(
                page.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_IMAGE])
            ):
                width, height = page.get_size()
                if width * height * 9 > MAX_PIXELS or max(width, height) > 5000:
                    raise ValueError
                yield ocr(page.render(scale=3).to_pil(), ref)
            page.close()


def word_pages(archive):
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    root = fromstring(archive.read("word/document.xml"))
    if root.tag != ns + "document":
        raise ValueError
    number, chunks = 1, []
    for node in root.iter():
        if node.tag == ns + "p":
            chunks.append("\n")
        elif node.tag == ns + "t":
            chunks.append(node.text or "")
        elif node.tag == ns + "tab":
            chunks.append("\t")
        elif node.tag == ns + "br" and node.get(ns + "type") == "page":
            yield segment(f"Logical page {number}", "".join(chunks))
            number += 1
            chunks = []
    if "".join(chunks).strip() or not any(
        n.startswith("word/media/") for n in archive.namelist()
    ):
        yield segment(f"Logical page {number}", "".join(chunks))


def sheets(data):
    book = load_workbook(
        BytesIO(data), read_only=True, keep_links=False, data_only=False
    )
    try:
        if not 1 <= len(book.worksheets) <= 50:
            raise ValueError
        for sheet in book.worksheets:
            sheet.reset_dimensions()
            lines = []
            for number, row in enumerate(sheet.rows, 1):
                if number > 50000 or len(row) > 2048:
                    raise ValueError
                values = [
                    f"{c.coordinate}={c.value}" for c in row if c.value is not None
                ]
                if values:
                    lines.append(" | ".join(values))
            yield segment(f"Sheet {sheet.title}", "\n".join(lines))
    finally:
        book.close()


def office(data, ext):
    if not data.startswith(b"PK\x03\x04"):
        raise ValueError
    with ZipFile(BytesIO(data)) as archive:
        names = archive.namelist()
        if (
            len(names) > 1000
            or len(set(names)) != len(names)
            or sum(i.file_size for i in archive.infolist()) > 40 * 1024**2
        ):
            raise ValueError
        if any(n.lower().endswith("vbaproject.bin") for n in names):
            raise ValueError
        types = fromstring(archive.read("[Content_Types].xml"))
        part, mime = (
            ("word/document.xml", "wordprocessingml.document")
            if ext == "docx"
            else ("xl/workbook.xml", "spreadsheetml.sheet")
        )
        expected = f"application/vnd.openxmlformats-officedocument.{mime}.main+xml"
        if not any(
            t.get("PartName") == "/" + part and t.get("ContentType") == expected
            for t in types
        ):
            raise ValueError
        if ext == "docx":
            yield from word_pages(archive)
        else:
            yield from sheets(data)
        for name in names:
            if name.startswith(("word/media/", "xl/media/")) and not name.endswith("/"):
                yield image_part(archive.read(name), f"Embedded image {name}")


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.chunks = []

    def handle_data(self, data):
        self.chunks.append(data)


def email_body(data):
    msg = BytesParser(policy=policy.default).parsebytes(data)
    if (
        msg.defects
        or not msg.get("From")
        or not any(msg.get(k) for k in ("Date", "Subject", "To"))
    ):
        raise ValueError
    body = msg.get_body(preferencelist=("plain", "html"))
    if body is None:
        raise ValueError
    text = body.get_content()
    if body.get_content_type() == "text/html":
        parser = PlainText()
        parser.feed(text)
        parser.close()
        text = " ".join(parser.chunks)
    return segment("Email body", text)


def parse(data, ext):
    if ext == "pdf":
        yield from pages(data)
    elif ext in ("docx", "xlsx"):
        yield from office(data, ext)
    elif ext == "eml":
        yield email_body(data)
    else:
        yield image_part(data, "Page 1", "PNG" if ext == "png" else "JPEG")


def worker_limits():
    if sys.platform == "win32":
        import pywintypes
        import win32api
        import win32job

        # The server holds the lifetime handle. Join before reading any input.
        try:
            job = win32job.OpenJobObject(
                win32job.JOB_OBJECT_ASSIGN_PROCESS, False, os.environ["LAWAI_JOB"]
            )
            try:
                win32job.AssignProcessToJobObject(job, win32api.GetCurrentProcess())
            finally:
                job.Close()
        except pywintypes.error:
            raise SystemExit(11) from None
        return

    import resource

    resource.setrlimit(resource.RLIMIT_AS, (768 * 1024**2,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (25, 25))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


if __name__ == "__main__":
    try:
        worker_limits()
    except (ImportError, OSError, KeyError, AttributeError, ValueError):
        sys.exit(11)
    try:
        parts = list(parse(sys.stdin.buffer.read(), sys.argv[1]))
        if (
            not parts
            or len(parts) > 150
            or sum(len(p["text"]) + len(p["reference"]) for p in parts) > 500_000
        ):
            raise ValueError
        print(json.dumps(parts, allow_nan=False))
    except (FileNotFoundError, subprocess.SubprocessError):
        sys.exit(12)
    except (MemoryError, ImportError):
        sys.exit(13)
    except (
        ValueError,
        KeyError,
        BadZipFile,
        SyntaxError,
        OSError,
        pdf.PdfiumError,
        Image.DecompressionBombError,
        csv.Error,
    ):
        # Document decoders raise a variety of format errors. Never expose
        # exception text, which can contain document contents.
        sys.exit(10)
