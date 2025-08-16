from fastapi import APIRouter, HTTPException, Query
from typing import Literal
from pathlib import Path

router = APIRouter()


@router.get("/logs")
def tail_logs(
    source: Literal["api", "worker"] = Query("worker"),
    lines: int = Query(200, ge=1, le=2000),
):
    logfile = Path("/logs") / f"{source}.log"
    if not logfile.exists():
        raise HTTPException(status_code=404, detail=f"Log file not found: {logfile}")
    with logfile.open("r", encoding="utf-8", errors="replace") as f:
        content = f.readlines()
    tail = content[-lines:]
    return {"source": source, "lines": len(tail), "log": tail}

