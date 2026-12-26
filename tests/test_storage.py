"""All storage tests use isolated directories, never the login account's database."""

from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import storage as st


class StorageTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.home = root / "初始 位置"
        self.dest = root / "我的战绩 #1"
        self.home.mkdir()
        self.dest.mkdir()
        self.folder, self.log = st.startup(self.home)
        self.addCleanup(lambda: self.log.db.close())
        self.log.update(1, "赢", "后手")
        self.log.update(None, "输", "先手", "胜")

    def move(self, folder, approved=None):
        self.log, archive = st.migrate(self.home, self.folder, self.log, folder, approved)
        self.folder = folder
        return archive

    def count(self, path):
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            return st.inspect_db(db)

    def test_migrate_pending_and_restart(self):
        before = self.log.session()
        self.move(self.dest)
        self.assertEqual(self.log.session(), before)
        self.log.update(1, "", "", "负")
        self.log.update(2, "赢", "后手", "胜")
        self.assertEqual(self.log.session().losses, 1)
        self.assertEqual(self.count(self.home / st.DATABASE), 2)
        self.assertEqual(self.count(self.dest / st.DATABASE), 3)
        self.log.db.close()
        self.folder, self.log = st.startup(self.home)
        self.assertEqual(self.folder, self.dest)
        self.assertEqual(self.log.summary()[:3], (3, 2, 1))
        self.assertEqual(self.log.session().total, 0)

    def test_default_requires_explicit_consent_and_archives(self):
        self.move(self.dest)
        self.log.update(2, "赢", "后手", "负")
        with self.assertRaises(FileExistsError):
            self.move(self.home)
        stamp, count = st.check_target(self.home / st.DATABASE)
        self.assertEqual(count, 2)
        backup = self.move(self.home, stamp)
        self.assertEqual(self.count(backup), 2)
        self.assertEqual(self.count(self.home / st.DATABASE), 3)
        self.assertEqual(st.configured(self.home)[0], self.home)

    def test_settings_failure_rolls_back_both_files(self):
        self.move(self.dest)
        self.log.update(2, "赢", "后手", "负")
        target = self.home / st.DATABASE
        original = target.read_bytes()
        with patch("storage.remember", side_effect=PermissionError("no access")):
            with self.assertRaises(PermissionError):
                self.move(self.home, st.fingerprint(target))
        self.assertEqual(target.read_bytes(), original)
        self.assertEqual(st.configured(self.home)[0], self.dest)
        self.log.update(1, "赢", "先手", "平")
        self.assertEqual(self.log.session().draws, 1)

    def test_do_not_create_empty_db_on_missing_drive(self):
        self.move(self.dest)
        self.log.db.close()
        other = self.dest.rename(self.dest.with_name("临时"))
        with self.assertRaises(FileNotFoundError):
            st.startup(self.home)
        self.assertFalse(self.dest.exists())
        self.folder, self.log = st.recover(self.home, other)
        self.assertEqual(st.configured(self.home)[0], other)

    def test_reject_changed_and_incompatible_target(self):
        dest = self.dest / st.DATABASE
        dest.write_bytes(b"unrelated file")
        with self.assertRaises((ValueError, sqlite3.Error)):
            self.move(self.dest)
        self.assertEqual(dest.read_bytes(), b"unrelated file")
        self.assertEqual(self.log.session().total, 2)

    def test_same_folder_and_manual_changes(self):
        self.log.change(self.log.keys[1], ("输", "先手", "负"))
        self.move(self.home)
        self.move(self.dest)
        self.log.update(1, "赢", "后手", "胜")
        self.assertEqual(self.log.session().losses, 1)
        self.assertEqual(self.log.session().total, 2)

    def test_stale_approval_is_rejected(self):
        self.move(self.dest)
        target = self.home / st.DATABASE
        identity = st.fingerprint(target)
        with closing(sqlite3.connect(target)) as old:
            old.execute("delete from matches")
            old.commit()
        with self.assertRaises(FileExistsError):
            self.move(self.home, identity)
        self.assertEqual(self.count(target), 0)
        self.assertEqual(self.log.session().total, 2)
