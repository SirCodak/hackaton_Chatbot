from datetime import datetime, timezone

from sqlalchemy import Column, Date, DateTime, Integer, String, func, text
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class UserQuota(Base):
    __tablename__ = "USER_QUOTAS"
    __table_args__ = {"schema": "PERSISTENCE_IA"}

    user_id = Column(String(256), primary_key=True, nullable=False)
    Interacciones_Restantes = Column(Integer, nullable=False, default=50)
    Limite_Interacciones = Column(Integer, nullable=False, default=50)
    Inicio_Cuota_Mensual = Column(
        Date,
        nullable=False,
        server_default=text("DATEFROMPARTS(YEAR(GETUTCDATE()), MONTH(GETUTCDATE()), 1)"),
    )
    Ultima_Actualizacion = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        server_default=func.getutcdate(),
    )
