import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import database


class DatabaseTests(unittest.TestCase):
    def test_initialize_migrates_existing_messages_and_records_tasks(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "an2x.sqlite3"
            db = sqlite3.connect(db_path)
            try:
                db.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT NOT NULL, content TEXT NOT NULL, agent TEXT NOT NULL, created_at TEXT NOT NULL)")
                db.execute("INSERT INTO messages(role, content, agent, created_at) VALUES ('user', 'old message', 'coordinator', '2025-01-01T00:00:00+00:00')")
                db.commit()
            finally:
                db.close()
            with patch.object(database, "DB_PATH", db_path):
                database.initialize()
                self.assertEqual(database.get_messages()[0]["content"], "old message")
                self.assertIsNone(database.get_messages()[0]["task_id"])
                database.create_task("task-1", "coordinator")
                database.add_task_event("task-1", "plan.created", "coordinator", {"tasks": [{"agent": "coding"}]})
                database.set_task_status("task-1", "completed", ["coding"])
                item = database.get_task("task-1")
                self.assertEqual(item["status"], "completed")
                self.assertEqual(item["agents_used"], ["coding"])
                self.assertEqual(item["events"][0]["details"]["tasks"][0]["agent"], "coding")


if __name__ == "__main__":
    unittest.main()
