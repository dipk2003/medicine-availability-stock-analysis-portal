from datetime import datetime, timezone
import os
from sqlalchemy import create_engine, String, Integer, Text, ForeignKey
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

def normalize_database_url(value: str) -> str:
    """Render provides a PostgreSQL URL; explicitly use the installed psycopg 3 driver."""
    if value.startswith('postgres://'):
        return 'postgresql+psycopg://' + value[len('postgres://'):]
    if value.startswith('postgresql://'):
        return 'postgresql+psycopg://' + value[len('postgresql://'):]
    return value

DATABASE_URL = normalize_database_url(os.getenv('DATABASE_URL', 'sqlite:///./demo.db'))
engine = create_engine(DATABASE_URL, connect_args={'check_same_thread': False} if DATABASE_URL.startswith('sqlite') else {}, pool_pre_ping=True)
SessionLocal = sessionmaker(engine, expire_on_commit=False)

class Base(DeclarativeBase): pass
class User(Base):
    __tablename__='users'
    id: Mapped[int]=mapped_column(primary_key=True)
    username: Mapped[str]=mapped_column(String(80),unique=True)
    password_hash: Mapped[str]=mapped_column(String(256))
    role: Mapped[str]=mapped_column(String(20))
    pharmacy_id: Mapped[int|None]=mapped_column(nullable=True)
class Session(Base):
    __tablename__='sessions'
    token_hash: Mapped[str]=mapped_column(String(64),primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id'))
    expires: Mapped[str]=mapped_column(String(40))
class Pharmacy(Base):
    __tablename__='pharmacies'
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(150))
    locality: Mapped[str]=mapped_column(String(80))
    address: Mapped[str]=mapped_column(String(200))
    licence: Mapped[str]=mapped_column(String(80))
    licence_status: Mapped[str]=mapped_column(String(30))
    updated_at: Mapped[str]=mapped_column(String(40))
    latitude: Mapped[str]=mapped_column(String(30))
    longitude: Mapped[str]=mapped_column(String(30))
class Medicine(Base):
    __tablename__='medicines'
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(100))
    hindi: Mapped[str]=mapped_column(String(100))
    strength: Mapped[str]=mapped_column(String(60))
    form: Mapped[str]=mapped_column(String(40))
class Batch(Base):
    __tablename__='batches'
    id: Mapped[int]=mapped_column(primary_key=True)
    pharmacy_id: Mapped[int]=mapped_column(ForeignKey('pharmacies.id'))
    medicine_id: Mapped[int]=mapped_column(ForeignKey('medicines.id'))
    code: Mapped[str]=mapped_column(String(60))
    expiry: Mapped[str]=mapped_column(String(10))
class Movement(Base):
    __tablename__='stock_movements'
    id: Mapped[int]=mapped_column(primary_key=True)
    batch_id: Mapped[int]=mapped_column(ForeignKey('batches.id'))
    kind: Mapped[str]=mapped_column(String(30))
    quantity: Mapped[int]=mapped_column(Integer)
    at: Mapped[str]=mapped_column(String(40))
    note: Mapped[str]=mapped_column(Text)
    actor: Mapped[str]=mapped_column(String(80))
class Snapshot(Base):
    __tablename__='snapshots'
    id: Mapped[int]=mapped_column(primary_key=True)
    batch_id: Mapped[int]=mapped_column(ForeignKey('batches.id'))
    quantity: Mapped[int]=mapped_column(Integer)
    at: Mapped[str]=mapped_column(String(40))
class Inspection(Base):
    __tablename__='inspections'
    id: Mapped[int]=mapped_column(primary_key=True)
    pharmacy_id: Mapped[int]=mapped_column(ForeignKey('pharmacies.id'))
    at: Mapped[str]=mapped_column(String(40))
    officer: Mapped[str]=mapped_column(String(80))
    notes: Mapped[str]=mapped_column(Text)
class PhysicalCount(Base):
    __tablename__='physical_counts'
    id: Mapped[int]=mapped_column(primary_key=True)
    inspection_id: Mapped[int]=mapped_column(ForeignKey('inspections.id'))
    batch_id: Mapped[int]=mapped_column(ForeignKey('batches.id'))
    physical: Mapped[int]=mapped_column(Integer)
    declared: Mapped[int]=mapped_column(Integer)
    ledger: Mapped[int]=mapped_column(Integer)
class Issue(Base):
    __tablename__='issues'
    id: Mapped[int]=mapped_column(primary_key=True)
    pharmacy_id: Mapped[int]=mapped_column(ForeignKey('pharmacies.id'))
    batch_id: Mapped[int|None]=mapped_column(ForeignKey('batches.id'),nullable=True)
    source_movement_id: Mapped[int|None]=mapped_column(ForeignKey('stock_movements.id'),nullable=True)
    label: Mapped[str]=mapped_column(String(180))
    explanation: Mapped[str]=mapped_column(Text)
    at: Mapped[str]=mapped_column(String(40))
class Audit(Base):
    __tablename__='audit_events'
    id: Mapped[int]=mapped_column(primary_key=True)
    at: Mapped[str]=mapped_column(String(40))
    actor: Mapped[str]=mapped_column(String(80))
    action: Mapped[str]=mapped_column(String(80))
    detail: Mapped[str]=mapped_column(Text)

def utcnow(): return datetime.now(timezone.utc).isoformat()
