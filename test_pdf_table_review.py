"""Exercise table-order detection and reviewed narration on a real PDF page."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

from pdf_sections import pdf_sections
from pdf_table_review import page_variants, reviewed_page_text, save_choice, scan_pdf


class PdfTableReviewTests(unittest.TestCase):
    def test_out_of_order_table_requires_review_and_accepts_edit(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "table.pdf"
            document = pymupdf.open()
            page = document.new_page(width=250, height=170)
            for x in (40, 140, 240):
                page.draw_line((x, 30), (x, 130))
            for y in (30, 80, 130):
                page.draw_line((40, y), (240, y))
            for x, y, value in ((50, 55, "Alpha label"), (50, 105, "Second row"),
                                (150, 55, "Bravo value"), (150, 105, "Delta value")):
                page.insert_text((x, y), value)
            document.save(path)
            document.close()
            with patch("pdf_table_review.REVIEWS", Path(directory) / "reviews"):
                _, review = scan_pdf(str(path))
                self.assertEqual(1, review["issues"][0]["page"])
                self.assertIn("row order", review["issues"][0]["reason"])
                with self.assertRaisesRegex(ValueError, "need review"):
                    reviewed_page_text(str(path))
                raw, proposed, image, boxes = page_variants(str(path), 1)
                self.assertTrue(raw and proposed and image and boxes)
                self.assertIn("Row 1", proposed)
                save_choice(str(path), 1, "custom", "Reviewed table in correct order.")
                sections = list(pdf_sections(str(path), reviewed_page_text(str(path))))
                self.assertIn("Reviewed table in correct order.", sections[0].text)


if __name__ == "__main__":
    unittest.main()
