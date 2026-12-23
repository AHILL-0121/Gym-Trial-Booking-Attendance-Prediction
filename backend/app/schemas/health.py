"""Schemas for API and database health diagnostics."""

from datetime import datetime
from typing import Dict, List

from pydantic import BaseModel


class ApiHealthResponse(BaseModel):
    status: str
    service: str
    version: str
    environment: str
    database_backend: str
    timestamp: datetime


class DatabaseHealthResponse(BaseModel):
    status: str
    database_backend: str
    latency_ms: float
    tables_count: int
    tables: List[str]
    row_counts: Dict[str, int]
    checked_at: datetime
