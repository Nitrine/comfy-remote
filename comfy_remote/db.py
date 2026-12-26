"""작업 기록 저장 (SQLite)"""
from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import asdict, dataclass, field
from pathlib import Path
import time


@dataclass
class Job:
    id: str
    group: str
    workflow: str
    source: str  # "web" 또는 확장 기능이 정한 출처 (예: "discord:<user id>")
    params: dict
    status: str = "queued"  # queued | running | done | error | canceled
    stage: str = ""
    value: int = 0
    max: int = 0
    prompt_id: str = ""
    images: list = field(default_factory=list)
    error: str = ""
    created: float = field(default_factory=time.time)
    finished: float = 0
    fav: bool = False
    hidden: bool = False  # 최근 결과 목록에서만 숨김 (파일·기록은 그대로)
    shared: list = field(default_factory=list)  # 확장 기능이 다른 곳으로 보낸 기록 (예: 디스코드 채널 이름)
    updated: float = field(default_factory=time.time)

    @property
    def active(self) -> bool:
        return self.status in ("queued", "running")

    def public(self) -> dict:
        d = asdict(self)
        d.pop("updated", None)
        return d


# 검색 대상: 장면 칸 프롬프트 + 캐릭터 태그·이름 + 그때 쓴 프리셋 고정 프롬프트 (부정 프롬프트는 제외)
SEARCH_TEXT = ("(coalesce(json_extract(params, '$.prompt'), '') || ' ' || "
               "coalesce(json_extract(params, '$.character_tags'), '') || ' ' || "
               "coalesce(json_extract(params, '$.character'), '') || ' ' || "
               "coalesce(json_extract(params, '$.fixed_used'), ''))")

def search_terms(query: str) -> list[str]:
    """검색어 나누기: 쉼표로만 나눠요. 'red eyes, pixel art' → ['red eyes', 'pixel art'] (태그 안 띄어쓰기는 그대로)"""
    out = []
    for t in query.split(","):
        t = re.sub(r"\s+", " ", t).strip()
        if t:
            out.append(t)
    return out[:8]


COLUMNS = ("id", "grp", "workflow", "source", "params", "status", "stage", "prompt_id",
           "images", "error", "created", "finished", "fav", "hidden", "shared")


class DB:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, grp TEXT, workflow TEXT, source TEXT, params TEXT,
                status TEXT, stage TEXT, prompt_id TEXT, images TEXT, error TEXT,
                created REAL, finished REAL, fav INTEGER)"""
        )
        self.conn.execute("CREATE INDEX IF NOT EXISTS jobs_created ON jobs(created)")
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(jobs)")}
        if "hidden" not in cols:  # 이전 버전 DB 업그레이드
            self.conn.execute("ALTER TABLE jobs ADD COLUMN hidden INTEGER DEFAULT 0")
        if "shared" not in cols:
            self.conn.execute("ALTER TABLE jobs ADD COLUMN shared TEXT DEFAULT '[]'")
        self.conn.commit()

    @staticmethod
    def _values(j: Job) -> tuple:
        return (j.id, j.group, j.workflow, j.source, json.dumps(j.params, ensure_ascii=False), j.status,
                j.stage, j.prompt_id, json.dumps(j.images, ensure_ascii=False), j.error, j.created,
                j.finished, int(j.fav), int(j.hidden), json.dumps(j.shared, ensure_ascii=False))

    _INSERT = f"INSERT OR REPLACE INTO jobs ({','.join(COLUMNS)}) VALUES ({','.join('?' * len(COLUMNS))})"

    def save(self, j: Job):
        self.conn.execute(self._INSERT, self._values(j))
        self.conn.commit()

    def save_many(self, jobs: list[Job]):
        """한 번에 여러 개 (예전 그림 불러오기처럼 많을 때 빠르게)"""
        self.conn.executemany(self._INSERT, [self._values(j) for j in jobs])
        self.conn.commit()

    @staticmethod
    def _row(r) -> Job:
        d = dict(zip(COLUMNS, r))
        return Job(
            id=d["id"], group=d["grp"], workflow=d["workflow"], source=d["source"],
            params=json.loads(d["params"] or "{}"), status=d["status"], stage=d["stage"] or "",
            prompt_id=d["prompt_id"] or "", images=json.loads(d["images"] or "[]"), error=d["error"] or "",
            created=d["created"] or 0, finished=d["finished"] or 0, fav=bool(d["fav"]),
            hidden=bool(d["hidden"]), shared=json.loads(d["shared"] or "[]"),
        )

    @staticmethod
    def _exclude(prefixes) -> tuple[list[str], list[str]]:
        conds, args = [], []
        for p in prefixes or ():
            conds.append("source NOT LIKE ? ESCAPE '\\'")
            args.append(p.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")
        return conds, args

    def recent(self, limit: int = 60, exclude_sources=()) -> list[Job]:
        conds, args = self._exclude(exclude_sources)
        where = f"WHERE {' AND '.join(conds)} " if conds else ""
        cur = self.conn.execute(f"SELECT {','.join(COLUMNS)} FROM jobs {where}ORDER BY created DESC LIMIT ?",
                                (*args, limit))
        return [self._row(r) for r in cur.fetchall()]

    def gallery(self, fav_only: bool = True, workflow: str | None = None, newest: bool = True, offset: int = 0,
                limit: int = 60, query: str = "", exclude_sources=()) -> tuple[int, list[Job], dict[str, int]]:
        """갤러리 목록: (조건에 맞는 개수, 이번 페이지, 워크플로별 개수)
        query 는 쉼표로 나눈 태그가 모두 들어 있는 것만 (대소문자 무시, 띄어쓰기와 _ 는 같은 걸로)"""
        base, bargs = ["status = 'done'", "images != '[]'"], []
        if fav_only:
            base.append("fav = 1")
        conds, cargs = self._exclude(exclude_sources)
        base += conds
        bargs += cargs
        for word in search_terms(query):
            esc = word.replace("\\", "\\\\").replace("%", "\\%")
            esc = re.sub(r"[ _]+", "_", esc)  # 'red eyes' 와 'red_eyes' 둘 다 걸리게 (LIKE 의 _ = 아무 글자 하나)
            base.append(f"{SEARCH_TEXT} LIKE ? ESCAPE '\\'")
            bargs.append(f"%{esc}%")
        counts = {wf: n for wf, n in self.conn.execute(
            f"SELECT workflow, COUNT(*) FROM jobs WHERE {' AND '.join(base)} GROUP BY workflow", bargs)}
        where, args = list(base), list(bargs)
        if workflow:
            where.append("workflow = ?")
            args.append(workflow)
        w = " AND ".join(where)
        total = self.conn.execute(f"SELECT COUNT(*) FROM jobs WHERE {w}", args).fetchone()[0]
        cur = self.conn.execute(
            f"SELECT {','.join(COLUMNS)} FROM jobs WHERE {w} ORDER BY created {'DESC' if newest else 'ASC'} "
            "LIMIT ? OFFSET ?", [*args, limit, offset])
        return total, [self._row(r) for r in cur.fetchall()], counts

    def backfill_fixed(self, lookup) -> int:
        rows = self.conn.execute(
            "SELECT id, workflow, params FROM jobs WHERE json_extract(params, '$.fixed_used') IS NULL").fetchall()
        for jid, wf, params in rows:
            d = json.loads(params or "{}")
            d["fixed_used"] = lookup(wf, d.get("preset"))
            self.conn.execute("UPDATE jobs SET params = ? WHERE id = ?", (json.dumps(d, ensure_ascii=False), jid))
        if rows:
            self.conn.commit()
        return len(rows)

    def count_images_since(self, ts: float) -> int:
        """ts 이후 끝난 작업의 이미지 수 (출처 상관없이 모두)"""
        cur = self.conn.execute(
            "SELECT COALESCE(SUM(json_array_length(images)), 0) FROM jobs WHERE status = 'done' AND created >= ?", (ts,))
        return int(cur.fetchone()[0] or 0)

    def character_last_used(self, exclude_sources=()) -> dict[str, float]:
        """저장된 캐릭터별로 마지막에 생성한 시각"""
        conds, args = self._exclude(exclude_sources)
        where = " AND ".join(["json_extract(params, '$.character') IS NOT NULL", *conds])
        return dict(self.conn.execute(
            f"SELECT json_extract(params, '$.character') AS c, MAX(created) FROM jobs WHERE {where} GROUP BY c", args))

    def count_favorites(self) -> int:
        return int(self.conn.execute("SELECT COUNT(*) FROM jobs WHERE fav = 1").fetchone()[0] or 0)

    def all_done(self) -> list[Job]:
        cur = self.conn.execute(f"SELECT {','.join(COLUMNS)} FROM jobs WHERE status = 'done' ORDER BY created")
        return [self._row(r) for r in cur.fetchall()]

    def get(self, job_id: str) -> Job | None:
        cur = self.conn.execute(f"SELECT {','.join(COLUMNS)} FROM jobs WHERE id = ?", (job_id,))
        r = cur.fetchone()
        return self._row(r) if r else None
