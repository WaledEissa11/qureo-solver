# -*- coding: utf-8 -*-
"""مسار البيانات: /data لو موجود وبيتكتب فيه، وإلا المسار القديم.

من غير Volume السلوك زي ما هو بالحرف، ومع Volume الحالة وقاعدة البيانات
بيفضلوا بعد إعادة النشر.
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import config
import order_bot


class TestConfigDataDir(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(str(self.tmp), ignore_errors=True))

    def test_a_writable_volume_is_used(self):
        volume = self.tmp / "data"
        volume.mkdir()
        fallback = self.tmp / "repo" / "data"
        self.assertEqual(config.resolve_data_dir(volume, fallback), volume)

    def test_without_a_volume_the_old_path_is_used(self):
        missing = self.tmp / "nope"
        fallback = self.tmp / "repo" / "data"
        self.assertEqual(config.resolve_data_dir(missing, fallback), fallback)

    def test_a_read_only_volume_falls_back(self):
        volume = self.tmp / "data"
        volume.mkdir()
        with mock.patch.object(config.os, "access", return_value=False):
            self.assertEqual(config.resolve_data_dir(volume, self.tmp / "repo" / "data"),
                             self.tmp / "repo" / "data")

    def test_the_database_path_follows_the_data_dir(self):
        self.assertEqual(config.DB_PATH, config.DATA_DIR / "qureo_v6.db")


class TestOrderBotStatePath(unittest.TestCase):

    def test_a_writable_data_dir_is_used(self):
        with mock.patch.object(order_bot.os.path, "isdir", return_value=True), \
                mock.patch.object(order_bot.os, "access", return_value=True):
            self.assertEqual(order_bot._data_dir(), "/data")

    def test_without_data_the_bot_keeps_its_own_folder(self):
        with mock.patch.object(order_bot.os.path, "isdir", return_value=False):
            self.assertEqual(order_bot._data_dir(), order_bot.BASE)

    def test_the_state_file_lands_in_the_chosen_folder(self):
        with mock.patch.object(order_bot.os.path, "isdir", return_value=True), \
                mock.patch.object(order_bot.os, "access", return_value=True), \
                mock.patch.dict(os.environ, {}, clear=True):
            path = os.path.join(order_bot._data_dir(), "order_state.json")
        self.assertTrue(path.startswith("/data"))


class TestLegacyDatabaseMigration(unittest.TestCase):

    def test_the_old_database_is_copied_once_into_the_volume(self):
        import database
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(str(tmp), ignore_errors=True))
        legacy_dir = tmp / "repo" / "data"
        legacy_dir.mkdir(parents=True)
        (legacy_dir / "qureo_v6.db").write_bytes(b"old-db")
        volume = tmp / "data"
        volume.mkdir()
        with mock.patch.object(config, "BASE_DIR", tmp / "repo"), \
                mock.patch.object(config, "DATA_DIR", volume), \
                mock.patch.object(database, "get_db"):
            self.assertTrue(database._migrate_legacy_db())
            self.assertEqual((volume / "qureo_v6.db").read_bytes(), b"old-db")
            # تاني مرة: مفيش نسخ فوق الموجود
            (volume / "qureo_v6.db").write_bytes(b"new-db")
            self.assertFalse(database._migrate_legacy_db())
            self.assertEqual((volume / "qureo_v6.db").read_bytes(), b"new-db")


if __name__ == "__main__":
    unittest.main()
