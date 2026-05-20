"""Skills 数据库模块 - 使用 ctypes 绕过 macOS SIP 限制加载 sqlite-vss"""

from pathlib import Path
from typing import Optional, Any
import json
import threading
import ctypes
import ctypes.util
from ctypes import c_void_p, c_char_p, c_int, c_int64, c_float, POINTER, byref, CFUNCTYPE, Structure
import struct
import numpy as np


# SQLite 常量
SQLITE_OK = 0
SQLITE_ROW = 100
SQLITE_DONE = 101


class SQLiteStmt:
    """SQLite 语句包装器"""
    def __init__(self, db: 'SQLiteDB', stmt: c_void_p):
        self._db = db
        self._stmt = stmt
    
    def __del__(self):
        if self._stmt:
            self._db.lib.sqlite3_finalize(self._stmt)
    
    def execute(self, params: tuple = ()) -> 'SQLiteStmt':
        """执行语句"""
        self.bind(params)
        self._db.lib.sqlite3_step(self._stmt)
        self._db.lib.sqlite3_reset(self._stmt)
        return self
    
    def bind(self, params: tuple) -> 'SQLiteStmt':
        """绑定参数"""
        for i, param in enumerate(params, 1):
            if param is None:
                self._db.lib.sqlite3_bind_null(self._stmt, i)
            elif isinstance(param, int):
                self._db.lib.sqlite3_bind_int64(self._stmt, i, param)
            elif isinstance(param, float):
                self._db.lib.sqlite3_bind_double(self._stmt, i, param)
            elif isinstance(param, str):
                self._db.lib.sqlite3_bind_text(self._stmt, i, param.encode('utf-8'), -1, None)
            elif isinstance(param, bytes):
                # BLOB
                blob = (c_char_p * 1)(param)
                self._db.lib.sqlite3_bind_blob(self._stmt, i, param, len(param), None)
            else:
                self._db.lib.sqlite3_bind_text(self._stmt, i, str(param).encode('utf-8'), -1, None)
        return self
    
    def fetchone(self) -> Optional[dict]:
        """获取一行"""
        result = self._db.lib.sqlite3_step(self._stmt)
        if result == SQLITE_ROW:
            return self._row_to_dict()
        return None
    
    def fetchall(self) -> list[dict]:
        """获取所有行"""
        results = []
        while self._db.lib.sqlite3_step(self._stmt) == SQLITE_ROW:
            results.append(self._row_to_dict())
        return results
    
    def _row_to_dict(self) -> dict:
        """将行转换为字典"""
        ncols = self._db.lib.sqlite3_column_count(self._stmt)
        row = {}
        for i in range(ncols):
            name = self._db.lib.sqlite3_column_name(self._stmt, i)
            if name:
                name = name.decode('utf-8')
            col_type = self._db.lib.sqlite3_column_type(self._stmt, i)
            
            if col_type == 1:  # NULL
                value = None
            elif col_type == 2:  # INTEGER
                value = self._db.lib.sqlite3_column_int64(self._stmt, i)
            elif col_type == 3:  # REAL
                value = self._db.lib.sqlite3_column_double(self._stmt, i)
            elif col_type == 4:  # TEXT
                text = self._db.lib.sqlite3_column_text(self._stmt, i)
                value = text.decode('utf-8') if text else None
            elif col_type == 5:  # BLOB
                blob = self._db.lib.sqlite3_column_blob(self._stmt, i)
                size = self._db.lib.sqlite3_column_bytes(self._stmt, i)
                value = ctypes.string_at(blob, size) if blob else None
            else:
                value = None
            
            if name:
                row[name] = value
        
        self._db.lib.sqlite3_step(self._stmt)  # Advance past this row
        return row


class SQLiteDB:
    """使用 ctypes 的 SQLite 数据库，绕过 macOS 限制"""
    
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._load_lib()
        self._open()
        self._load_vss()
        # 开始事务
        self.exec("BEGIN")
    
    def _load_lib(self):
        """加载 SQLite 库"""
        lib_path = ctypes.util.find_library('sqlite3')
        if not lib_path:
            raise ImportError("Cannot find SQLite3")
        
        self.lib = ctypes.CDLL(lib_path)
        
        # 设置函数签名
        self.lib.sqlite3_open.argtypes = [c_char_p, POINTER(c_void_p)]
        self.lib.sqlite3_open.restype = c_int
        
        self.lib.sqlite3_close.argtypes = [c_void_p]
        self.lib.sqlite3_close.restype = c_int
        
        self.lib.sqlite3_prepare_v2.argtypes = [c_void_p, c_char_p, c_int, POINTER(c_void_p), POINTER(c_char_p)]
        self.lib.sqlite3_prepare_v2.restype = c_int
        
        self.lib.sqlite3_step.argtypes = [c_void_p]
        self.lib.sqlite3_step.restype = c_int
        
        self.lib.sqlite3_finalize.argtypes = [c_void_p]
        self.lib.sqlite3_finalize.restype = c_int
        
        self.lib.sqlite3_reset.argtypes = [c_void_p]
        self.lib.sqlite3_reset.restype = c_int
        
        self.lib.sqlite3_errmsg.argtypes = [c_void_p]
        self.lib.sqlite3_errmsg.restype = c_char_p
        
        self.lib.sqlite3_enable_load_extension.argtypes = [c_void_p, c_int]
        self.lib.sqlite3_enable_load_extension.restype = c_int
        
        self.lib.sqlite3_load_extension.argtypes = [c_void_p, c_char_p, c_char_p, POINTER(c_char_p)]
        self.lib.sqlite3_load_extension.restype = c_int
        
        self.lib.sqlite3_changes.argtypes = [c_void_p]
        self.lib.sqlite3_changes.restype = c_int
        
        self.lib.sqlite3_column_count.argtypes = [c_void_p]
        self.lib.sqlite3_column_count.restype = c_int
        
        self.lib.sqlite3_column_name.argtypes = [c_void_p, c_int]
        self.lib.sqlite3_column_name.restype = c_char_p
        
        self.lib.sqlite3_column_type.argtypes = [c_void_p, c_int]
        self.lib.sqlite3_column_type.restype = c_int
        
        self.lib.sqlite3_column_int.argtypes = [c_void_p, c_int]
        self.lib.sqlite3_column_int.restype = c_int
        
        self.lib.sqlite3_column_int64.argtypes = [c_void_p, c_int]
        self.lib.sqlite3_column_int64.restype = c_int64
        
        self.lib.sqlite3_column_double.argtypes = [c_void_p, c_int]
        self.lib.sqlite3_column_double.restype = c_float
        
        self.lib.sqlite3_column_text.argtypes = [c_void_p, c_int]
        self.lib.sqlite3_column_text.restype = c_char_p
        
        self.lib.sqlite3_column_blob.argtypes = [c_void_p, c_int]
        self.lib.sqlite3_column_blob.restype = c_void_p
        
        self.lib.sqlite3_column_bytes.argtypes = [c_void_p, c_int]
        self.lib.sqlite3_column_bytes.restype = c_int
        
        self.lib.sqlite3_bind_text.argtypes = [c_void_p, c_int, c_char_p, c_int, c_void_p]
        self.lib.sqlite3_bind_text.restype = c_int
        
        self.lib.sqlite3_bind_blob.argtypes = [c_void_p, c_int, c_void_p, c_int, c_void_p]
        self.lib.sqlite3_bind_blob.restype = c_int
        
        self.lib.sqlite3_bind_null.argtypes = [c_void_p, c_int]
        self.lib.sqlite3_bind_null.restype = c_int
        
        self.lib.sqlite3_bind_int64.argtypes = [c_void_p, c_int, c_int64]
        self.lib.sqlite3_bind_int64.restype = c_int
        
        self.lib.sqlite3_bind_double.argtypes = [c_void_p, c_int, c_float]
        self.lib.sqlite3_bind_double.restype = c_int
    
    def _open(self):
        """打开数据库"""
        self.db = c_void_p()
        result = self.lib.sqlite3_open(self.db_path.encode(), byref(self.db))
        if result != SQLITE_OK:
            raise RuntimeError(f"Cannot open database: {self.errmsg()}")
    
    def errmsg(self) -> str:
        return self.lib.sqlite3_errmsg(self.db).decode('utf-8')
    
    def _load_vss(self):
        """加载 vss 扩展"""
        self._vss_available = False
        
        try:
            import sqlite_vss
            ext_dir = Path(sqlite_vss.__file__).parent
            vector_ext = str(ext_dir / "vector0.dylib")
            vss_ext = str(ext_dir / "vss0.dylib")
            
            self.lib.sqlite3_enable_load_extension(self.db, 1)
            
            err = c_char_p()
            result = self.lib.sqlite3_load_extension(self.db, vector_ext.encode(), None, byref(err))
            if result != SQLITE_OK:
                return
            
            result = self.lib.sqlite3_load_extension(self.db, vss_ext.encode(), None, byref(err))
            if result != SQLITE_OK:
                return
            
            self._vss_available = True
        except Exception:
            pass
    
    def execute(self, sql: str, params: tuple = ()) -> SQLiteStmt:
        """执行 SQL 并返回语句对象"""
        stmt = c_void_p()
        tail = c_char_p()
        result = self.lib.sqlite3_prepare_v2(self.db, sql.encode(), -1, byref(stmt), byref(tail))
        if result != SQLITE_OK:
            raise RuntimeError(f"SQL error: {self.errmsg()}")
        
        sqlite_stmt = SQLiteStmt(self, stmt)
        if params:
            sqlite_stmt.bind(params)
        
        return sqlite_stmt
    
    def exec(self, sql: str, params: tuple = ()) -> None:
        """执行 SQL 并立即执行"""
        stmt = self.execute(sql, params)
        self.lib.sqlite3_step(stmt._stmt)
        self.lib.sqlite3_reset(stmt._stmt)
    
    def exec_batch(self, sql: str) -> None:
        """执行多条 SQL 语句"""
        self.exec(sql)
    
    def commit(self):
        """提交事务"""
        self.exec("COMMIT")
        self.exec("BEGIN")
    
    def close(self):
        """关闭数据库"""
        if self.db:
            self.lib.sqlite3_close(self.db)
            self.db = None


class Skill:
    """Skill 数据模型"""
    def __init__(
        self, id: str, name: str, description: str = "", directory: str = "",
        tags: list[str] | None = None, repo_owner: Optional[str] = None,
        repo_name: Optional[str] = None, repo_branch: str = "main",
        readme_url: Optional[str] = None, content: str = "",
        metadata: dict | None = None, source: str = "unknown", installs: int = 0,
    ):
        self.id = id
        self.name = name
        self.description = description
        self.directory = directory
        self.tags = tags or []
        self.repo_owner = repo_owner
        self.repo_name = repo_name
        self.repo_branch = repo_branch
        self.readme_url = readme_url
        self.content = content
        self.metadata = metadata or {}
        self.source = source
        self.installs = installs


class SkillsDatabase:
    """Skills 检索数据库 - 使用 ctypes 加载 sqlite-vss"""
    
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self._local = threading.local()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        # 获取 embedding 维度
        self._embedding_dim = 768
        try:
            from skills_search_mcp.config import settings
            self._embedding_dim = settings.embedding_dim or 768
        except Exception:
            pass
    
    @property
    def db(self) -> SQLiteDB:
        """获取线程安全的数据库连接"""
        if not hasattr(self._local, "db") or self._local.db is None:
            self._local.db = SQLiteDB(str(self.db_path))
        return self._local.db
    
    def initialize(self) -> None:
        """初始化数据库"""
        conn = self.db
        
        # 检查 vss 是否可用
        vss_available = conn._vss_available
        
        # 创建 VSS 表
        if vss_available:
            try:
                conn.exec(f"CREATE VIRTUAL TABLE IF NOT EXISTS skills_vss USING vss0(embedding({self._embedding_dim}))")
                conn.exec("CREATE TABLE IF NOT EXISTS skills_vss_rebuild (skill_id TEXT PRIMARY KEY, embedding BLOB, indexed INTEGER DEFAULT 0)")
            except Exception as e:
                print(f"VSS table creation failed: {e}")
                vss_available = False
        
        # skills 元数据表
        conn.exec("""CREATE TABLE IF NOT EXISTS skills (id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT DEFAULT '', directory TEXT NOT NULL, tags TEXT DEFAULT '[]', repo_owner TEXT, repo_name TEXT, repo_branch TEXT DEFAULT 'main', readme_url TEXT, content TEXT DEFAULT '', metadata TEXT DEFAULT '{}', source TEXT DEFAULT 'unknown', installs INTEGER DEFAULT 0, created_at INTEGER DEFAULT (strftime('%s', 'now')), updated_at INTEGER DEFAULT (strftime('%s', 'now')))""")
        
        # FTS5 表
        conn.exec("""CREATE VIRTUAL TABLE IF NOT EXISTS skills_fts USING fts5(name, description, tags, content, content='skills', content_rowid='rowid')""")
        
        # FTS 触发器
        conn.exec("""CREATE TRIGGER IF NOT EXISTS skills_fts_insert AFTER INSERT ON skills BEGIN INSERT INTO skills_fts(rowid, name, description, tags, content) VALUES (NEW.rowid, NEW.name, NEW.description, NEW.tags, NEW.content); END""")
        conn.exec("""CREATE TRIGGER IF NOT EXISTS skills_fts_delete AFTER DELETE ON skills BEGIN INSERT INTO skills_fts(skills_fts, rowid, name, description, tags, content) VALUES ('delete', OLD.rowid, OLD.name, OLD.description, OLD.tags, OLD.content); END""")
        conn.exec("""CREATE TRIGGER IF NOT EXISTS skills_fts_update AFTER UPDATE ON skills BEGIN INSERT INTO skills_fts(skills_fts, rowid, name, description, tags, content) VALUES ('delete', OLD.rowid, OLD.name, OLD.description, OLD.tags, OLD.content); INSERT INTO skills_fts(rowid, name, description, tags, content) VALUES (NEW.rowid, NEW.name, NEW.description, NEW.tags, NEW.content); END""")
        
        # 配置表
        conn.exec("CREATE TABLE IF NOT EXISTS config (key TEXT PRIMARY KEY, value TEXT)")

    def upsert_skill(self, skill: Skill) -> None:
        conn = self.db
        conn.execute(
            """INSERT OR REPLACE INTO skills
            (id, name, description, directory, tags, repo_owner, repo_name, repo_branch,
             readme_url, content, metadata, source, installs, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, COALESCE((SELECT created_at FROM skills WHERE id = ?), strftime('%s', 'now')), strftime('%s', 'now'))""",
            (skill.id, skill.name, skill.description, skill.directory, json.dumps(skill.tags),
             skill.repo_owner, skill.repo_name, skill.repo_branch, skill.readme_url,
             skill.content, json.dumps(skill.metadata), skill.source, skill.installs, skill.id),
        )
        conn.commit()

    def search_bm25(self, query: str, limit: int = 20) -> list[dict]:
        try:
            stmt = self.db.execute(
                """SELECT s.*, bm25(skills_fts) as bm25_rank
                FROM skills_fts f JOIN skills s ON s.rowid = f.rowid
                WHERE skills_fts MATCH ? ORDER BY bm25_rank LIMIT ?""",
                (query, limit),
            )
            return stmt.fetchall()
        except Exception:
            return []

    def upsert_embedding(self, skill_id: str, embedding: list[float]) -> None:
        conn = self.db
        conn.execute(
            """CREATE TABLE IF NOT EXISTS embeddings (skill_id TEXT PRIMARY KEY, embedding BLOB)"""
        )
        conn.execute(
            """INSERT OR REPLACE INTO embeddings (skill_id, embedding) VALUES (?, ?)""",
            (skill_id, np.array(embedding, dtype=np.float32).tobytes()),
        )
        conn.commit()

    def search_vector(self, embedding: list[float], limit: int = 20) -> list[dict]:
        if not self.db._vss_available:
            return []
        try:
            emb_bytes = np.array(embedding, dtype=np.float32).tobytes()
            stmt = self.db.execute(
                """SELECT s.*, vss_search_skills_vss(?, 50) as similarity
                FROM skills_vss v JOIN skills s ON s.rowid = v.rowid
                ORDER BY similarity DESC LIMIT ?""",
                (emb_bytes, limit),
            )
            return stmt.fetchall()
        except Exception:
            return []

    def get_skill(self, skill_id: str) -> Optional[dict]:
        stmt = self.db.execute("SELECT * FROM skills WHERE id = ?", (skill_id,))
        return stmt.fetchone()

    def get_all_skills(self, limit: int = 100, offset: int = 0, source: Optional[str] = None) -> list[dict]:
        if source:
            stmt = self.db.execute(
                "SELECT * FROM skills WHERE source = ? ORDER BY name LIMIT ? OFFSET ?",
                (source, limit, offset),
            )
        else:
            stmt = self.db.execute(
                "SELECT * FROM skills ORDER BY name LIMIT ? OFFSET ?",
                (limit, offset),
            )
        return stmt.fetchall()

    def get_stats(self) -> dict:
        conn = self.db
        stmt = conn.execute("SELECT COUNT(*) FROM skills")
        row = stmt.fetchone()
        skill_count = row['COUNT(*)'] if row else 0
        
        indexed_count = 0
        if conn._vss_available:
            try:
                stmt = conn.execute("SELECT COUNT(*) FROM skills_vss")
                row = stmt.fetchone()
                indexed_count = row['COUNT(*)'] if row else 0
            except Exception:
                pass
        
        stmt = conn.execute("SELECT source, COUNT(*) FROM skills GROUP BY source")
        source_stats = {}
        while True:
            row = stmt.fetchone()
            if not row:
                break
            source_stats[row['source']] = row['COUNT(*)']
        
        return {
            "total_skills": skill_count,
            "indexed_skills": indexed_count,
            "unindexed_skills": skill_count - indexed_count,
            "vss_available": conn._vss_available,
            "source_stats": source_stats,
            "db_path": str(self.db_path),
            "db_size_mb": self.db_path.stat().st_size / 1024 / 1024 if self.db_path.exists() else 0,
        }

    def get_config(self, key: str) -> Optional[str]:
        stmt = self.db.execute("SELECT value FROM config WHERE key = ?", (key,))
        row = stmt.fetchone()
        return row['value'] if row else None

    def set_config(self, key: str, value: str) -> None:
        self.db.execute("INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)", (key, value))
        self.db.commit()

    def close(self) -> None:
        if hasattr(self._local, "db") and self._local.db:
            self._local.db.close()
            self._local.db = None
