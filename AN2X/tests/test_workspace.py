import tempfile
import unittest
from pathlib import Path

from app.tools.workspace import apply_approved_edits, make_edit, read_workspace_files, resolve_workspace_path


class WorkspaceTests(unittest.TestCase):
    def test_path_rules_and_approval_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "src" / "main.py"
            source.parent.mkdir()
            source.write_text("print('old')\n", encoding="utf-8")

            self.assertEqual(read_workspace_files(root, ["src/main.py"])["src/main.py"], "print('old')\r\n")
            for protected in ("../outside.py", ".env", "data/private.db", ".venv/bin/python.exe"):
                with self.subTest(path=protected), self.assertRaises(ValueError):
                    resolve_workspace_path(root, protected)

            edit = make_edit(root, "src/main.py", "print('new')\n", {"src/main.py"})
            self.assertEqual(source.read_text(encoding="utf-8"), "print('old')\n")
            changed = apply_approved_edits(root, [edit], {"src/main.py"})
            self.assertEqual(changed, ["src/main.py"])
            self.assertEqual(source.read_text(encoding="utf-8"), "print('new')\n")

    def test_stale_proposal_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            file = root / "module.py"
            file.write_text("before\n", encoding="utf-8")
            edit = make_edit(root, "module.py", "proposed\n", {"module.py"})
            file.write_text("changed after proposal\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "changed"):
                apply_approved_edits(root, [edit], {"module.py"})
            self.assertEqual(file.read_text(encoding="utf-8"), "changed after proposal\n")


if __name__ == "__main__":
    unittest.main()
