import io
import os
import shutil
import uuid
from pathlib import Path

import fitz
import img2pdf
import pypandoc
import pytesseract
from flask import Flask, render_template, request, send_file
from PIL import Image
from werkzeug.utils import secure_filename

# --- Tesseract startup check ---
# In Docker (Render), apt-get puts tesseract on the system PATH automatically.
# On Windows (local dev), install from https://github.com/tesseract-ocr/tesseract/releases
# and ensure the install directory is on your PATH.
# We log the result at startup so it's immediately visible in Render's runtime logs.
try:
    _tess_version = pytesseract.get_tesseract_version()
    print(f"Tesseract ready — version {_tess_version}", flush=True)
except Exception as _tess_err:
    print(f"WARNING: Tesseract not available — {_tess_err}", flush=True)


app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024
app.secret_key = os.environ.get("SECRET_KEY", "universal-converter-secret")

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_FOLDER = BASE_DIR / "uploads"

# Wipe the uploads folder on every server start so orphaned files from
# interrupted requests or previous deployments never accumulate on disk.
if UPLOAD_FOLDER.exists():
    shutil.rmtree(UPLOAD_FOLDER)
UPLOAD_FOLDER.mkdir()

IMAGE_FORMATS = {"jpg", "jpeg", "png", "webp", "bmp", "gif", "tif", "tiff"}
DOC_FORMATS = {"md", "txt", "html", "htm", "rtf", "epub", "docx"}


@app.route("/", methods=["GET", "POST"])
@app.route("/convert", methods=["GET", "POST"])
def converter():
    if request.method == "GET":
        return render_template("index.html")

    if "file" not in request.files:
        return render_template("index.html", error="Please choose a file to convert."), 400

    uploaded_file = request.files["file"]
    target_format = request.form.get("format", "pdf").strip().lower()

    if uploaded_file.filename == "":
        return render_template("index.html", error="Please choose a file to convert."), 400

    safe_name = secure_filename(uploaded_file.filename)
    source_extension = Path(safe_name).suffix.lower()
    unique_name = f"{uuid.uuid4().hex}_{safe_name}"
    source_path = UPLOAD_FOLDER / unique_name
    uploaded_file.save(source_path)

    try:
        output_path = convert_file(source_path, source_extension, target_format)
        
        with open(output_path, "rb") as f:
            file_data = f.read()
        io_stream = io.BytesIO(file_data)
        
        if source_path.exists():
            source_path.unlink()
        if output_path.exists():
            output_path.unlink()
            
        return send_file(io_stream, as_attachment=True, download_name=output_path.name)
    except Exception as exc:  # pragma: no cover - runtime path
        # Always clean up the uploaded source file even when conversion fails
        # so that failed requests never leave orphaned files on disk.
        if source_path.exists():
            source_path.unlink()
        return render_template("index.html", error=str(exc)), 400


def convert_file(source_path: Path, source_extension: str, target_format: str) -> Path:
    target_format = target_format.lower()
    if target_format.startswith("."):
        target_format = target_format[1:]
        
    ext = source_extension.lower()
    if ext.startswith("."):
        ext = ext[1:]

    if ext in IMAGE_FORMATS and target_format in IMAGE_FORMATS:
        return convert_image_to_image(source_path, target_format)
        
    if ext in DOC_FORMATS and target_format in DOC_FORMATS:
        return convert_document(source_path, ext, target_format)
        
    if target_format == "pdf":
        if ext in IMAGE_FORMATS:
            return convert_image_to_pdf(source_path, target_format)
        if ext in DOC_FORMATS:
            return convert_document(source_path, ext, target_format)
            
    if ext == "pdf" and target_format in IMAGE_FORMATS:
        return convert_pdf_to_image(source_path, target_format)

    if target_format == "txt":
        if ext in IMAGE_FORMATS:
            return convert_image_to_txt(source_path)
        if ext == "pdf":
            return convert_pdf_to_txt(source_path)

    if ext in DOC_FORMATS and target_format in IMAGE_FORMATS:
        intermediate_pdf = convert_document(source_path, ext, "pdf")
        return convert_pdf_to_image(intermediate_pdf, target_format)

    raise ValueError(f"Conversion from {ext} to {target_format} is not supported.")


def convert_image_to_pdf(source_path: Path, target_format: str) -> Path:
    output_path = source_path.with_suffix(".pdf")
    with source_path.open("rb") as source_handle:
        pdf_bytes = img2pdf.convert(source_handle)
    output_path.write_bytes(pdf_bytes)
    return output_path


def convert_image_to_image(source_path: Path, target_format: str) -> Path:
    image = Image.open(source_path)
    if image.mode in {"RGBA", "LA", "P"}:
        image = image.convert("RGB")

    output_path = source_path.with_suffix(f".{target_format if target_format != 'jpg' else 'jpeg'}")
    image.save(output_path)
    image.close()
    return output_path


def convert_pdf_to_image(source_path: Path, target_format: str) -> Path:
    document = fitz.open(source_path)
    page = document[0]
    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
    output_extension = "png" if target_format in {"png"} else "jpeg"
    output_path = source_path.with_suffix(f".{output_extension}")
    pix.save(output_path)
    document.close()
    return output_path


def convert_image_to_txt(source_path: Path) -> Path:
    """Extract text from an image directly using Tesseract OCR."""
    image = Image.open(source_path)
    text = pytesseract.image_to_string(image)
    image.close()
    output_path = source_path.with_suffix(".txt")
    output_path.write_text(text, encoding="utf-8")
    return output_path


def convert_pdf_to_txt(source_path: Path) -> Path:
    """Extract text from a PDF using Smart Extraction.

    Attempt 1 — Native text extraction via PyMuPDF (instant, no OCR needed).
    Attempt 2 — OCR fallback via Tesseract for scanned/image-only PDFs.
    """
    output_path = source_path.with_suffix(".txt")
    document = fitz.open(source_path)

    # Attempt native text extraction across all pages.
    pages_text = [page.get_text() for page in document]
    full_text = "".join(pages_text).strip()

    if full_text:
        # Native text found — fast path, no OCR needed.
        document.close()
        output_path.write_text(full_text, encoding="utf-8")
        return output_path

    # Fallback: scanned PDF — render each page as an image and OCR it.
    ocr_parts = []
    for page in document:
        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        ocr_parts.append(pytesseract.image_to_string(img))
    document.close()

    output_path.write_text("".join(ocr_parts), encoding="utf-8")
    return output_path


def convert_document(source_path: Path, source_extension: str, target_format: str) -> Path:
    try:
        pypandoc.get_pandoc_version()
    except OSError as exc:
        raise RuntimeError("Pandoc is required for document conversions. Install Pandoc and try again.") from exc

    extension_to_pandoc_format = {
        "md": "markdown",
        "txt": "markdown",
        "html": "html",
        "htm": "html",
        "rtf": "rtf",
        "epub": "epub",
        "docx": "docx",
    }
    input_format = extension_to_pandoc_format.get(source_extension)
    if not input_format:
        raise ValueError(f"Unsupported source extension: {source_extension}")

    output_path = source_path.with_suffix(f".{target_format}")

    if target_format == "pdf":
        temp_html_path = source_path.with_suffix(".html.tmp")
        try:
            pypandoc.convert_file(
                str(source_path),
                "html",
                format=input_format,
                outputfile=str(temp_html_path),
                extra_args=["--standalone"]
            )
            html_content = temp_html_path.read_text(encoding="utf-8")
        finally:
            if temp_html_path.exists():
                temp_html_path.unlink()

        story = fitz.Story(html=html_content)
        writer = fitz.DocumentWriter(str(output_path))
        mediabox = fitz.paper_rect("letter")
        where = mediabox + (36, 36, -36, -36)
        more = 1
        while more:
            device = writer.begin_page(mediabox)
            more, _ = story.place(where)
            story.draw(device)
            writer.end_page()
        writer.close()
    else:
        pypandoc.convert_file(
            str(source_path),
            target_format,
            format=input_format,
            outputfile=str(output_path),
            extra_args=["--standalone"]
        )

    return output_path



if __name__ == "__main__":
    app.run(debug=True)
