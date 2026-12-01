# Rashan360 AI — Database Backup & Restore Guide (Phase 13)

**Date**: 2026-12-01  
**Database**: `backend/rashan360.db` (SQLite, Alembic head `b1101_phase11_analytics`)

---

## 1. Safe Online Backup Command (Windows / PowerShell)
Always use SQLite's online backup API (`sqlite3.Connection.backup()`) rather than raw file copy so active WAL frames are flushed cleanly:

```powershell
cd E:\Rashan360\backend
.\.venv\Scripts\python.exe -c "import sqlite3, pathlib, datetime; ts=datetime.datetime.now().strftime('%Y%m%d_%H%M%S'); dst=pathlib.Path(f'../backups/rashan360_{ts}.db'); dst.parent.mkdir(exist_ok=True); src_c=sqlite3.connect('rashan360.db'); dst_c=sqlite3.connect(dst); src_c.backup(dst_c); dst_c.close(); src_c.close(); print('Backup written:', dst)"
```

## 2. Verified Phase 13 Backup & Restore Test
- **Backup Created**: `backups/rashan360_pre_phase13_20261201.db` (`4,218,880` bytes, git-ignored).
- **Isolated Restore Verification** (restored to temp DB and audited):
  - `PRAGMA integrity_check`: `ok`
  - `PRAGMA foreign_key_check`: `0` violations
  - `alembic_version`: `b1101_phase11_analytics`
  - Authentic PBS observations: `2,880`
  - Authentic Avenzo observations: `42`
  - Demo rows in DB: `0`

## 3. Restore Procedure (Offline Recovery)
1. Stop the FastAPI backend process on port `8001`.
2. Copy the verified backup into place (removing stale `-wal` / `-shm` sidecars if present):
   ```powershell
   Remove-Item E:\Rashan360\backend\rashan360.db-wal, E:\Rashan360\backend\rashan360.db-shm -ErrorAction SilentlyContinue
   Copy-Item E:\Rashan360\backups\rashan360_pre_phase13_20261201.db E:\Rashan360\backend\rashan360.db -Force
   ```
3. Run integrity verification (`PRAGMA integrity_check; PRAGMA foreign_key_check;`) and restart Uvicorn.
