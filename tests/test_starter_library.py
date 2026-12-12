from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from bsa.knowledge import starter


class StarterTests(TestCase):
    def test_project_library_has_priority(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            with patch.object(starter.workspace, "project_root", return_value=root):
                self.assertEqual(starter.library().name, "starter-library")
                (root / "library").mkdir()
                self.assertEqual(starter.library(), root / "library")

    def test_do_not_replace_existing_cases_or_accept_wrong_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            folder = root / "runs" / "starter-library" / starter.SAMPLES[0]
            folder.mkdir(parents=True)
            wrong = {"evidence": {"files": {"model": "wrong"}}}
            with (
                patch.object(starter.workspace, "ROOT", root),
                patch.object(starter.cases, "load", return_value=wrong),
                patch.object(starter.case_samples, "sample") as download,
            ):
                with self.assertRaisesRegex(ValueError, "existing reference"):
                    starter.install()
                download.assert_not_called()
