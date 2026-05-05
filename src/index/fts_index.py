"""SQLite FTS5 full-text search index wrapper."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any


class FtsIndex:
    """SQLite FTS5 全文检索索引。

    使用 MetadataStore 的整数 chunk_id 作为 rowid，
    存储 chunk_id (str)、paper_id (str) 和 content 三列。
    """

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._conn: sqlite3.Connection | None = None

    def _get_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(str(self._db_path))
            self._conn.execute("PRAGMA journal_mode=WAL")
        return self._conn

    def create_table(self) -> None:
        conn = self._get_conn()
        conn.execute(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                chunk_id UNINDEXED,
                paper_id UNINDEXED,
                content,
                tokenize='porter unicode61'
            )
            """
        )
        conn.commit()

    def add_chunks(self, chunks: list[dict[str, Any]], int_ids: list[int]) -> None:
        if len(chunks) != len(int_ids):
            raise ValueError("chunks and int_ids must have the same length")
        conn = self._get_conn()
        rows = []
        for chunk, int_id in zip(chunks, int_ids):
            rows.append((
                int_id,
                chunk.get("id", ""),
                chunk.get("paper_id", ""),
                chunk.get("content", ""),
            ))
        conn.executemany(
            "INSERT OR REPLACE INTO chunks_fts(rowid, chunk_id, paper_id, content) VALUES (?, ?, ?, ?)",
            rows,
        )
        conn.commit()

    def search(
        self,
        query: str,
        top_k: int,
        paper_id: str | None = None,
    ) -> list[tuple[int, float]]:
        """BM25 全文检索。

        Returns:
            list of (int_chunk_id, bm25_score)，分数已取反（高 = 更相关）。
        """
        if not query.strip():
            return []
        conn = self._get_conn()
        # FTS5 MATCH 查询
        # bm25() 返回负数（越小越相关），取反使高分=好
        if paper_id:
            sql = """
                SELECT rowid, -bm25(chunks_fts) AS score
                FROM chunks_fts
                WHERE chunks_fts MATCH ? AND paper_id = ?
                ORDER BY score DESC
                LIMIT ?
            """
            params = (query, paper_id, top_k)
        else:
            sql = """
                SELECT rowid, -bm25(chunks_fts) AS score
                FROM chunks_fts
                WHERE chunks_fts MATCH ?
                ORDER BY score DESC
                LIMIT ?
            """
            params = (query, top_k)
        try:
            rows = conn.execute(sql, params).fetchall()
        except sqlite3.OperationalError:
            # 查询语法错误时返回空
            return []
        return [(int(row[0]), float(row[1])) for row in rows]

    def chunk_count(self) -> int:
        conn = self._get_conn()
        row = conn.execute("SELECT COUNT(*) FROM chunks_fts").fetchone()
        return int(row[0]) if row else 0

    def drop_and_recreate(self) -> None:
        conn = self._get_conn()
        conn.execute("DROP TABLE IF EXISTS chunks_fts")
        conn.commit()
        self.create_table()

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None

    def __del__(self) -> None:
        self.close()
