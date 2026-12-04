"""Unified data model (workbook sheet 'Data Schema', F011).

Works on SQLite (local dev) and PostgreSQL (production). Every table carries
tenant_id (F047). In Postgres, enable row-level security on these tables
(see migrations/postgres_rls.sql).
"""
from __future__ import annotations

from sqlalchemy import (JSON, Boolean, Column, DateTime, Float, ForeignKeyConstraint, Integer, MetaData,
                        PrimaryKeyConstraint, SmallInteger, String, Table, Text, UniqueConstraint)

metadata = MetaData()

tenant = Table(
    "tenant", metadata,
    Column("tenant_id", String(64), primary_key=True),
    Column("name", String(200), nullable=False),
    Column("industry", String(64)),
    Column("is_synthetic", Boolean, default=False, nullable=False),
    Column("created_at", DateTime(timezone=True)),
)

# Silver layer: one row per comment/review/reply, first 8 fields match the starter CSV.
verbatim = Table(
    "verbatim", metadata,
    Column("tenant_id", String(64), nullable=False),
    Column("platform", String(32), nullable=False),
    Column("comment_id", String(128), nullable=False),
    Column("post_id", String(256)),
    Column("parent_id", String(128)),
    Column("created_at", DateTime(timezone=True)),
    Column("text", Text, nullable=False, default=""),
    Column("rating", SmallInteger),
    Column("reply_text", Text),
    Column("author_hash", String(32)),
    Column("location_id", String(128)),
    Column("ingested_at", DateTime(timezone=True)),
    Column("source_file", String(256)),
    Column("is_synthetic", Boolean, default=False, nullable=False),
    Column("raw", JSON),
    PrimaryKeyConstraint("tenant_id", "platform", "comment_id"),
)

# Per-comment NLP/GenAI labels (one row per verbatim).
enrichment = Table(
    "enrichment", metadata,
    Column("tenant_id", String(64), nullable=False),
    Column("platform", String(32), nullable=False),
    Column("comment_id", String(128), nullable=False),
    Column("clean_text", Text),
    Column("language", String(16)),
    Column("script", String(16)),
    Column("sentiment", String(16)),
    Column("sentiment_score", Float),
    Column("sentiment_confidence", Float),
    Column("emotion", String(32)),
    Column("intent", String(32)),
    Column("topic_id", Integer),
    Column("is_spam", Boolean, default=False),
    Column("keywords", JSON),
    Column("model_version", String(64)),
    Column("labeled_by", String(16), default="model"),
    Column("enriched_at", DateTime(timezone=True)),
    PrimaryKeyConstraint("tenant_id", "platform", "comment_id"),
    ForeignKeyConstraint(["tenant_id", "platform", "comment_id"],
                         ["verbatim.tenant_id", "verbatim.platform", "verbatim.comment_id"],
                         ondelete="CASCADE"),
)

# Multi-label mapping of a verbatim to client dimensions (F024).
dimension_label = Table(
    "dimension_label", metadata,
    Column("tenant_id", String(64), nullable=False),
    Column("platform", String(32), nullable=False),
    Column("comment_id", String(128), nullable=False),
    Column("dimension", String(128), nullable=False),
    Column("sub_dimension", String(128), nullable=False, default=""),
    Column("polarity", String(16)),
    Column("confidence", Float),
    Column("method", String(16)),  # keyword | similarity | llm | analyst
    PrimaryKeyConstraint("tenant_id", "platform", "comment_id", "dimension", "sub_dimension"),
)

topic = Table(
    "topic", metadata,
    Column("tenant_id", String(64), nullable=False),
    Column("topic_id", Integer, nullable=False),
    Column("label", String(200)),
    Column("description", Text),
    Column("keywords", JSON),
    Column("size", Integer),
    Column("labeled_by", String(16)),  # keywords | llm | analyst
    Column("model_version", String(64)),
    PrimaryKeyConstraint("tenant_id", "topic_id"),
)

# Versioned client taxonomy (M7, F042).
dimension_config = Table(
    "dimension_config", metadata,
    Column("tenant_id", String(64), nullable=False),
    Column("version", Integer, nullable=False),
    Column("config", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True)),
    PrimaryKeyConstraint("tenant_id", "version"),
)

# Incremental sync checkpoints per tenant x source (F006).
sync_checkpoint = Table(
    "sync_checkpoint", metadata,
    Column("tenant_id", String(64), nullable=False),
    Column("platform", String(32), nullable=False),
    Column("last_created_at", DateTime(timezone=True)),
    Column("last_run_at", DateTime(timezone=True)),
    Column("last_status", String(200)),
    Column("rows_last_run", Integer),
    PrimaryKeyConstraint("tenant_id", "platform"),
)

# Analyst corrections feeding MLOps (F041, M10).
label_feedback = Table(
    "label_feedback", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("tenant_id", String(64), nullable=False),
    Column("platform", String(32), nullable=False),
    Column("comment_id", String(128), nullable=False),
    Column("field", String(32), nullable=False),  # sentiment | intent | dimension | topic
    Column("old_value", String(128)),
    Column("new_value", String(128), nullable=False),
    Column("user_role", String(16)),
    Column("created_at", DateTime(timezone=True)),
    UniqueConstraint("tenant_id", "platform", "comment_id", "field", "created_at"),
)

# Simple audit trail (F049 starts here).
audit_log = Table(
    "audit_log", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("tenant_id", String(64)),
    Column("role", String(16)),
    Column("action", String(64), nullable=False),
    Column("detail", Text),
    Column("created_at", DateTime(timezone=True)),
)
