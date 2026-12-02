"""Core database configuration and shared SQLAlchemy setup."""

from sqlalchemy import MetaData, create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

import redis

# Config will be injected from settings; defaults for local dev
SQLALCHEMY_DATABASE_URL = "postgresql://postgres:postgres@localhost/mentorcloud"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    pool_pre_ping=True,
    future=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    future=True,
)

# Naming convention for consistent constraint names in migrations
metadata = MetaData(
    naming_convention={
        "ix": "ix_%(column_0_label)s",
        "uq": "uq_%(table_name)s_%(column_0_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "pk": "pk_%(table_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "ix": "ix_%(table_name)s_%(column_0_name)s",
    },
)

Base = declarative_base(metadata=metadata)

# Redis client for cache/queue
redis_client = redis.Redis(host="localhost", port=6379, db=0, decode_responses=True)


def get_session():
    """Return a new DB session."""
    return SessionLocal()