# makes tests/ importable for `python -m unittest discover`
# BAHTHLAB_TEST_GUARD: التستات بتشتغل على قاعدة مؤقتة، مش قاعدة البوت الحقيقية
import tempfile as _tf
from pathlib import Path as _P
try:
    import database as _db
    _db.DB_PATH = _P(_tf.mkdtemp(prefix="bahthlab-test-")) / "test.db"
    _db.init_db()
except Exception:
    pass
