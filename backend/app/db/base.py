"""
SQLAlchemy declarative base.
All ORM models will import Base from here.
No models exist yet — they will be added in M1+ migrations.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
