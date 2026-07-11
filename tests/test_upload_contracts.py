import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from app.service.upload_service import (
    UploadValidationError,
    parse_requested_filenames,
    store_uploaded_image,
)


def make_png_bytes(width=8, height=8):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), color="white").save(buffer, format="PNG")
    return buffer.getvalue()


class FilenameContractTests(unittest.TestCase):
    def test_traversal_and_absolute_names_are_rejected(self):
        malicious_names = [
            "../../outside.jpg",
            "20260101/../../outside.jpg",
            "C:\\temp\\outside.jpg",
            "/tmp/outside.jpg",
            "20260101..\\outside.jpg",
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            for name in malicious_names:
                with self.subTest(name=name):
                    with self.assertRaises(UploadValidationError):
                        store_uploaded_image(root, name, make_png_bytes())

    def test_valid_image_is_stored_below_upload_root(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            stored = store_uploaded_image(
                root, "20260101123456789_00001.png", make_png_bytes()
            )

            self.assertTrue(stored.is_file())
            self.assertTrue(stored.is_relative_to(root.resolve()))
            self.assertEqual(stored.parent.name, "20260101")

    def test_extension_spoofing_and_oversized_images_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            with self.assertRaises(UploadValidationError):
                store_uploaded_image(
                    root, "20260101123456789_00001.jpg", make_png_bytes()
                )
            with self.assertRaises(UploadValidationError):
                store_uploaded_image(
                    root,
                    "20260101123456789_00001.png",
                    b"x" * (10 * 1024 * 1024 + 1),
                )


class MultipartContractTests(unittest.TestCase):
    def test_filename_json_must_match_uploaded_file_count(self):
        with self.assertRaises(UploadValidationError):
            parse_requested_filenames(
                ['["20260101123456789_00001.jpg"]'], expected_count=2
            )

    def test_filename_json_accepts_the_existing_valid_shape(self):
        names = parse_requested_filenames(
            ['["20260101123456789_00001.jpg"]'], expected_count=1
        )
        self.assertEqual(names, ["20260101123456789_00001.jpg"])


class ModelLifecycleContractTests(unittest.TestCase):
    def test_model_is_cached_and_loaded_with_safe_torch_contract(self):
        source = (
            Path(__file__).resolve().parents[1]
            / "app"
            / "service"
            / "estimate_ml_service.py"
        ).read_text(encoding="utf-8-sig")

        self.assertIn("@lru_cache(maxsize=1)", source)
        self.assertIn("weights_only=True", source)
        self.assertNotIn("weights_only=False", source)
        self.assertIn("torch.inference_mode()", source)

    def test_cost_output_discloses_demo_heuristic(self):
        source = (
            Path(__file__).resolve().parents[1]
            / "app"
            / "service"
            / "estimate_ml_service.py"
        ).read_text(encoding="utf-8-sig")

        self.assertIn('"estimation_method"', source)
        self.assertIn("Demo heuristic only", source)


if __name__ == "__main__":
    unittest.main()
