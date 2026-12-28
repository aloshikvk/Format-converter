# Universal File Converter

A simple Flask-based web app for converting common file types.

## Features
- Image to PDF
- Image to image formats
- PDF to image
- Document conversion through Pandoc when available

## Run locally
1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Start the app:
   ```bash
   python app.py
   ```
3. Open http://127.0.0.1:5000/

## Notes
- Pandoc must be installed on the system for document conversions.
- The app stores uploaded files in the uploads folder during conversion.
