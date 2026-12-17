"""Tiny Supabase client (PostgREST + Storage) using the service-role key. Server-side only."""
import json
import httpx

from . import config


class DB:
    def __init__(self, url: str = None, key: str = None):
        self.url = (url or config.SUPABASE_URL).rstrip("/")
        key = key or config.SUPABASE_KEY
        if not self.url or not key:
            raise RuntimeError("Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY")
        self.h = {"apikey": key, "Authorization": f"Bearer {key}"}
        self.c = httpx.Client(timeout=60)

    # ---- tables ----
    def select(self, table: str, params: dict = None) -> list:
        r = self.c.get(f"{self.url}/rest/v1/{table}", params=params or {}, headers=self.h)
        r.raise_for_status()
        return r.json()

    def insert(self, table: str, rows, on_conflict: str = None, ignore_duplicates=False, returning=True):
        if isinstance(rows, dict):
            rows = [rows]
        if not rows:
            return []
        prefer = ["return=representation" if returning else "return=minimal"]
        params = {}
        if on_conflict:
            params["on_conflict"] = on_conflict
            prefer.append("resolution=ignore-duplicates" if ignore_duplicates else "resolution=merge-duplicates")
        r = self.c.post(f"{self.url}/rest/v1/{table}", params=params,
                        headers={**self.h, "Prefer": ",".join(prefer), "Content-Type": "application/json"},
                        content=json.dumps(rows, default=str))
        if r.status_code >= 400:
            raise RuntimeError(f"insert into {table} failed ({r.status_code}): {r.text[:500]}")
        return r.json() if returning else []

    def update(self, table: str, match: dict, values: dict):
        params = {k: f"eq.{v}" for k, v in match.items()}
        r = self.c.patch(f"{self.url}/rest/v1/{table}", params=params,
                         headers={**self.h, "Prefer": "return=minimal", "Content-Type": "application/json"},
                         content=json.dumps(values, default=str))
        r.raise_for_status()

    def rpc(self, fn: str, args: dict):
        r = self.c.post(f"{self.url}/rest/v1/rpc/{fn}", headers={**self.h, "Content-Type": "application/json"},
                        content=json.dumps(args))
        r.raise_for_status()
        return r.json()

    # ---- storage ----
    def upload(self, path: str, data: bytes, content_type: str):
        r = self.c.post(f"{self.url}/storage/v1/object/{config.BUCKET}/{path}", content=data,
                        headers={**self.h, "Content-Type": content_type, "x-upsert": "true"})
        r.raise_for_status()


class DryDB:
    """Stand-in used with --dry-run: prints what would be written."""
    def __init__(self, agencies):
        self._agencies = agencies
        self.written = []

    def select(self, table, params=None):
        if table == "agencies":
            return self._agencies
        return []

    def insert(self, table, rows, **kw):
        rows = [rows] if isinstance(rows, dict) else rows
        out = []
        for i, r in enumerate(rows):
            r = {**r, "id": len(self.written) + i + 1}
            out.append(r)
        self.written.extend((table, r) for r in out)
        return out

    def update(self, *a, **k):
        pass

    def rpc(self, *a, **k):
        return None

    def upload(self, path, data, content_type):
        self.written.append(("storage", {"path": path, "bytes": len(data)}))
