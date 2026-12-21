"""Verify vector diagrams are detected and their descriptions reach PDF text."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

from document_chat import requested_figure_page
from pdf_figures import FigureDescriptions
from pdf_sections import pdf_sections


class PdfFigureTests(unittest.TestCase):
    def test_captioned_vector_diagram_description_is_inserted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "diagram.pdf"
            document = pymupdf.open()
            page = document.new_page(width=400, height=400)
            page.draw_rect(pymupdf.Rect(75, 120, 155, 175))
            page.draw_rect(pymupdf.Rect(230, 120, 320, 175))
            page.draw_line((155, 147), (230, 147))
            page.insert_text((90, 150), "Plan")
            page.insert_text((242, 150), "Use")
            page.insert_text((75, 200), "Figure 1 Plan to use")
            document.new_page(width=400, height=400)
            document.save(path)
            document.close()
            with patch("pdf_figures.FIGURE_CACHE", Path(directory) / "reviews"), \
                 patch("pdf_figures.ollama.chat", return_value={"message": {
                     "content": "An arrow runs from Plan to Use."}}) as model:
                figures = FigureDescriptions(str(path))
                self.assertEqual(1, len(figures.data["figures"]))
                notes = figures.for_page(1)
                self.assertEqual("An arrow runs from Plan to Use.", notes[0][1])
                self.assertEqual(notes, figures.for_page(1))
                self.assertEqual(1, model.call_count)
                sections = list(pdf_sections(str(path), figure_notes=figures.for_page))
                self.assertIn("Figure description: An arrow runs from Plan to Use.",
                              sections[0].text)
                self.assertEqual("An arrow runs from Plan to Use.",
                                 figures.describe_uncaptioned_page(2))
                self.assertEqual(2, model.call_count)

    def test_page_request(self) -> None:
        self.assertEqual(35, requested_figure_page("Describe the diagram on page 35"))
        self.assertIsNone(requested_figure_page("Summarise the PDF"))


if __name__ == "__main__":
    unittest.main()
