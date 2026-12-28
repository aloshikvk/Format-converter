#!/usr/bin/env bash
# Exit immediately on any error
set -o errexit

echo "--- STARTING BUILD ---"

echo "--- Updating apt package list ---"
apt-get update -y

echo "--- Installing system dependencies ---"
apt-get install -y tesseract-ocr libtesseract-dev poppler-utils pandoc

echo "--- CHECKING IF TESSERACT EXISTS ---"
which tesseract || echo "TESSERACT NOT FOUND IN PATH!"
ls -l /usr/bin/tesseract || echo "FILE NOT FOUND IN /usr/bin/"

echo "--- LISTING /usr/bin/ for tesseract entries ---"
ls /usr/bin/ | grep tesseract || echo "NO TESSERACT FILES IN /usr/bin/"

echo "--- Tesseract version ---"
tesseract --version || echo "COULD NOT RUN: tesseract --version"

# Hard-stop if Tesseract is definitely not usable
if ! command -v tesseract &> /dev/null; then
    echo "ERROR: Tesseract installation FAILED. Aborting build."
    exit 1
fi

echo "--- Installing Python requirements ---"
pip install -r requirements.txt

echo "--- BUILD COMPLETE ---"
