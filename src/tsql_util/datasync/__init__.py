"""Upsert-only data sync: build MERGE scripts from snapshot CSVs.

See docs/data-sync-plan.md for the design and CLI usage.
"""

from tsql_util.datasync.merge_builder import DataSyncError
from tsql_util.datasync.pipeline import build_datasync_sql

__all__ = ["DataSyncError", "build_datasync_sql"]
