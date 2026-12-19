"""Streaming DOCX must preserve text order, truncation and late parse errors."""

from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from docx_text import read_docx, NS


def document(body: str) -> str:
    return f'<w:document xmlns:w="{NS[1:-1]}"><w:body>{body}</w:body></w:document>'


class DocxTextTest(unittest.TestCase):
    def test_exact_preorder_and_boundaries(self):
        fixtures = [
            '<w:p><w:r><w:t>  café 🦆 </w:t></w:r><w:r><w:t>17.50 &amp; not 30</w:t></w:r></w:p><w:p/>',
            '<w:p><w:r><w:t>Alpha</w:t></w:r><w:p><w:r><w:t>Nested</w:t></w:r></w:p><w:r><w:t>Omega</w:t></w:r></w:p><w:p><w:r><w:t>Tail</w:t></w:r></w:p>',
            '<w:p/>'*100+'<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Table text</w:t></w:r></w:p></w:tc></w:tr></w:tbl>',
            '<w:p><w:r><w:t>'+('  \u2003\n'*20000)+'Start'+(' \t'*20000)+'</w:t></w:r></w:p>',
        ]
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'sample.docx'
            for body in fixtures:
                xml=document(body)
                tree=ET.fromstring(xml)
                expected='\n'.join(''.join(n.text or '' for n in p.iter(NS+'t')) for p in tree.findall('.//'+NS+'p')).strip()
                with ZipFile(path,'w') as archive: archive.writestr('word/document.xml',xml)
                before=path.read_bytes()
                for limit in (None,-1,0,1,7,16000,200000):
                    result=expected
                    if limit is not None and len(result)>limit:
                        result=result[:limit]+f'\n[Document truncated at {limit:,} characters]'
                    self.assertEqual(read_docx(path,limit),result)
                self.assertEqual(path.read_bytes(),before)

    def test_empty_and_late_invalid_xml_are_not_hidden_by_limit(self):
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'sample.docx'
            with ZipFile(path,'w') as archive:
                archive.writestr('word/document.xml',document('<w:p><w:r><w:t> \n </w:t></w:r></w:p>'))
            with self.assertRaisesRegex(ValueError,'No readable text'): read_docx(path,0)
            with ZipFile(path,'w') as archive:
                archive.writestr('word/document.xml',document('<w:p><w:r><w:t>Valid</w:t></w:r></w:p>'*3000)+'</broken>')
            with self.assertRaises(ET.ParseError): read_docx(path,1)

    def test_attachment_dispatch_handles_large_xml_and_checks_its_tail(self):
        from attachments import read_attachment
        body='<!--'+('padding'*50000)+'--><w:p><w:r><w:t>  Keep café, not 30. </w:t></w:r></w:p>'
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'sample.docx'
            with ZipFile(path,'w') as archive: archive.writestr('word/document.xml',document(body))
            for limit in (None,0,4,500):
                self.assertEqual(read_attachment(str(path),limit),read_docx(path,limit))
            with ZipFile(path,'w') as archive: archive.writestr('word/document.xml',document(body)+'</broken>')
            with self.assertRaises(ET.ParseError): read_attachment(str(path),1)

    def test_nonstandard_paragraph_root_still_matches_descendant_only_selection(self):
        xml=f'<w:p xmlns:w="{NS[1:-1]}"><w:r><w:t>Root excluded</w:t></w:r><w:p><w:r><w:t>Child retained</w:t></w:r></w:p></w:p>'
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'sample.docx'
            with ZipFile(path,'w') as archive: archive.writestr('word/document.xml',xml)
            self.assertEqual(read_docx(path,None),'Child retained')
