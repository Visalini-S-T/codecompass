import datetime
import os

from sqlalchemy import Column, DateTime, ForeignKey, Integer, LargeBinary, String, Text, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

os.makedirs("data", exist_ok=True)

# To switch to PostgreSQL later, only this line changes.
DATABASE_URL = "sqlite:///data/codecompass.db"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()


def now():
    return datetime.datetime.now(datetime.timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    email = Column(String, unique=True, nullable=False, index=True)
    password_hash = Column(String, nullable=False)
    created_at = Column(DateTime, default=now)


class Repository(Base):
    __tablename__ = "repositories"

    id = Column(String, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    url = Column(String, nullable=False)
    status = Column(String, default="PENDING")   # PENDING, INDEXING, READY, FAILED
    error = Column(Text, nullable=True)
    chunk_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=now)


class Chunk(Base):
    __tablename__ = "chunks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    repo_id = Column(String, ForeignKey("repositories.id"), index=True)
    file_path = Column(String, nullable=False)
    start_line = Column(Integer)
    end_line = Column(Integer)
    content = Column(Text)
    embedding = Column(LargeBinary)   # 384 float32 numbers stored as bytes


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    repo_id = Column(String, ForeignKey("repositories.id"), index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    role = Column(String, nullable=False)        # "user" or "bot"
    content = Column(Text, nullable=False)
    sources_json = Column(Text, nullable=True)   # the sources list, saved as JSON text
    created_at = Column(DateTime, default=now)


class Insight(Base):
    __tablename__ = "insights"

    repo_id = Column(String, ForeignKey("repositories.id"), primary_key=True)
    content_json = Column(Text, nullable=False)   # overview and guide, saved as JSON text
    created_at = Column(DateTime, default=now)


def init_db():
    Base.metadata.create_all(engine)