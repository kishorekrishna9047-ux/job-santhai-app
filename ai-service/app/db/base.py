from sqlalchemy import BigInteger, Integer
from sqlalchemy.orm import DeclarativeBase

# MySQL uses BIGINT AUTO_INCREMENT; SQLite tests require INTEGER for AUTOINCREMENT
PK_TYPE = BigInteger().with_variant(Integer, "sqlite")


class Base(DeclarativeBase):
    """SQLAlchemy declarative base for all JobSanthai models."""
