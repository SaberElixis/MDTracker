"""User-selected match storage. Only the Tk thread holds a writable connection."""

from contextlib import closing
from datetime import datetime
import os
from pathlib import Path
import sqlite3
import tempfile

from ledger import Ledger

DATABASE = "战绩.db"
PREFERENCE = "战绩目录.txt"


def configured(home):
    try:
        value = (home / PREFERENCE).read_text(encoding="utf-8-sig").strip()
    except FileNotFoundError:
        return home, True  # Initial install, or upgrade from a fixed-path version.
    if value == ".":
        return home, False
    if not Path(value).is_absolute() or "\x00" in value:
        raise ValueError("保存的战绩路径无效，请重新选择数据库。")
    return Path(value), False


def remember(home, folder):
    # Publish the preference only after the new database is ready for use.
    value = "." if folder == home else str(folder)
    with tempfile.NamedTemporaryFile(dir=home, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(value.encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())
        except Exception:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(home / PREFERENCE)
    finally:
        temp.unlink(missing_ok=True)


def inspect_db(conn):
    if conn.execute("pragma quick_check(1)").fetchone() != ("ok",):
        raise ValueError("战绩库完整性检查失败。")
    columns = conn.execute("pragma table_info(matches)").fetchall()
    if [row[1] for row in columns] != ["id", "stamp", "coin", "turn", "outcome"]:
        raise ValueError("此文件不是助手支持的战绩库。")
    return conn.execute("select count(*) from matches").fetchone()[0]


def open_ledger(folder, create=False):
    path = folder / DATABASE
    mode = "rwc" if create else "rw"
    conn = sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True, timeout=2)
    try:
        conn.execute("pragma trusted_schema=off")
        if not create:
            columns = conn.execute("pragma table_info(matches)").fetchall()
            if [row[1] for row in columns] != ["id", "stamp", "coin", "turn", "outcome"]:
                raise ValueError("找不到兼容的对局记录表。")
        result = Ledger(conn)
        with conn:
            conn.execute("begin immediate")
            conn.execute("delete from matches where 0")
        return result
    except Exception:
        conn.close()
        raise


def startup(home):
    folder, initial = configured(home)
    if not initial and not (folder / DATABASE).is_file():
        raise FileNotFoundError(f"找不到战绩库，请检查磁盘是否已连接。\n{folder / DATABASE}")
    return folder, open_ledger(folder, initial and not (folder / DATABASE).exists())


def recover(home, folder):
    current = open_ledger(folder)
    try:
        inspect_db(current.db)
        remember(home, folder)
        return folder, current
    except Exception:
        current.db.close()
        raise


def fingerprint(path):
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def check_target(path):
    if path.is_symlink() or any(Path(str(path) + ext).exists()
                               for ext in ("-wal", "-shm", "-journal")):
        raise ValueError("目标位置有链接或数据库日志。请关闭占用该库的程序，或选择空文件夹。")
    if not path.exists():
        return None, 0
    identity = fingerprint(path)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=1)) as conn:
        conn.execute("pragma trusted_schema=off")
        count = inspect_db(conn)
    return identity, count


def copy_progress(status, remaining, total):
    if status in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
        raise sqlite3.OperationalError("数据库正在使用，请稍后重试。")


def migrate(home, source, current, folder, approved=None):
    """Return the active ledger and any archived target. The source file is retained."""
    folder = folder.resolve(strict=True)
    dest = folder / DATABASE
    if source.samefile(folder):
        return current, None
    if current.db.in_transaction:
        raise RuntimeError("尚有战绩正在写入，请稍后重试。")
    if dest.exists() and dest.samefile(source / DATABASE):
        raise ValueError("目标和当前战绩库指向同一文件。")
    if check_target(dest)[0] != approved:
        raise FileExistsError("目标目录已改变，请重新确认。")
    expected = current.db.execute("select count(*) from matches").fetchone()[0]
    active = current.db.execute("select id from active_session").fetchall()
    archived = None
    new = None
    placed = False
    with tempfile.NamedTemporaryFile(dir=folder, prefix=".md-", suffix=".tmp",
                                     delete=False) as f:
        temp = Path(f.name)
    try:
        with closing(sqlite3.connect(temp)) as out:
            current.db.backup(out, pages=256, progress=copy_progress)
            out.execute("pragma journal_mode=delete")
            if inspect_db(out) != expected:
                raise ValueError("迁移后的记录条数不一致。")
        if check_target(dest)[0] != approved:
            raise FileExistsError("目标目录已改变，请重新确认。")
        if approved is not None:
            archive = folder / datetime.now().strftime("战绩-迁入前-%Y%m%d-%H%M%S-%f.db")
            dest.rename(archive)
            archived = archive
        # On Windows rename refuses to replace a file that appeared in the meantime.
        temp.rename(dest)
        placed = True
        new = open_ledger(folder)
        with new.db:
            new.db.executemany("insert into active_session values(?)", active)
        new.keys = current.keys.copy()
        new.manual = current.manual.copy()
        if new.session() != current.session():
            raise ValueError("本次运行统计校验失败。")
        remember(home, folder)
    except Exception:
        if new is not None:
            new.db.close()
        if placed:
            dest.unlink()
        if archived is not None:
            archived.rename(dest)
        raise
    finally:
        temp.unlink(missing_ok=True)
    current.db.close()
    return new, archived
