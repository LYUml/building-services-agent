import tempfile
import unittest
from pathlib import Path

import ezdxf
import pymupdf

from bsa.storey_sheet_check import printed_content, sheet_origin


class StoreyPlotWindow(unittest.TestCase):
    def test_lower_right_sheet_origin_and_decoy_line(self):
        layout=ezdxf.new().modelspace()
        corners=[(-1189,0),(0,0),(0,841),(-1189,841)]
        for a,b in zip(corners,corners[1:]+corners[:1]):
            layout.add_line(a,b)
        layout.add_line((0,0),(1189,0))
        self.assertEqual(sheet_origin(layout,(1189,841)),(-1189,0))

    def test_border_and_title_alone_do_not_pass_printed_content(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"plot.pdf"
            with pymupdf.open() as doc:
                page=doc.new_page()
                page.insert_text((50,50),"M-201")
                page.draw_rect(page.rect)
                doc.save(path)
            with self.assertRaisesRegex(ValueError,"50.00 L/s"):
                printed_content(path,"M-201",[dict(text="50.00 L/s")],[])
