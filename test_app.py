import os
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from app import app, convert_file


class ConverterAppTests(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True)
        self.client = app.test_client()

    def test_homepage_renders(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Universal File Converter", response.get_data(as_text=True))

    def test_image_upload_to_pdf(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            image_path = os.path.join(tmp_dir, "sample.png")
            Image.new("RGB", (20, 20), color="red").save(image_path)

            with open(image_path, "rb") as handle:
                response = self.client.post(
                    "/",
                    data={"file": (handle, "sample.png"), "format": "pdf"},
                    content_type="multipart/form-data",
                )

            self.assertEqual(response.status_code, 200)
            self.assertIn("application/pdf", response.content_type)
            response.close()

    def test_office_input_is_not_supported(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            source_path = Path(tmp_dir) / "sample.odt"
            source_path.write_text("sample", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "not supported"):
                convert_file(source_path, ".odt", "docx")

    def test_docx_target_is_supported(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            source_path = Path(tmp_dir) / "sample.md"
            source_path.write_text("sample", encoding="utf-8")

            output_path = convert_file(source_path, ".md", "docx")
            self.assertTrue(output_path.exists())
            self.assertEqual(output_path.suffix, ".docx")

    def test_txt_to_pdf_conversion(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            source_path = Path(tmp_dir) / "sample.txt"
            source_path.write_text("This is some sample text.", encoding="utf-8")

            output_path = convert_file(source_path, ".txt", "pdf")
            self.assertTrue(output_path.exists())
            self.assertEqual(output_path.suffix, ".pdf")

    def test_txt_upload_to_pdf(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            txt_path = os.path.join(tmp_dir, "sample.txt")
            with open(txt_path, "w", encoding="utf-8") as f:
                f.write("Hello world!")

            with open(txt_path, "rb") as handle:
                response = self.client.post(
                    "/",
                    data={"file": (handle, "sample.txt"), "format": "pdf"},
                    content_type="multipart/form-data",
                )

            self.assertEqual(response.status_code, 200)
            self.assertIn("application/pdf", response.content_type)
            response.close()


if __name__ == "__main__":
    unittest.main()

