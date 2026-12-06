from sqlalchemy import Column, DateTime, Integer, String, func
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class LogUsage(Base):
    __tablename__ = "LOG_USAGE"
    __table_args__ = {"schema": "PERSISTENCE_IA"}

    id = Column(Integer, primary_key=True, autoincrement=True)
    Usuario = Column(String(255), nullable=False)
    Fecha_Registro = Column(DateTime, nullable=False, server_default=func.getdate())
