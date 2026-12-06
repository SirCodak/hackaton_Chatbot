from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class QuotaResponse(BaseModel):
    Interacciones_Restantes: int = Field(description="Interactions remaining this month")
    Limite_Interacciones: int = Field(description="Monthly interaction limit")
    Inicio_Cuota_Mensual: date = Field(
        description="Month the current quota applies to (first day of month)"
    )
    Ultima_Actualizacion: datetime = Field(description="Last time the quota was updated")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "Interacciones_Restantes": 45,
                "Limite_Interacciones": 50,
                "Inicio_Cuota_Mensual": "2026-04-01",
                "Ultima_Actualizacion": "2026-04-21T10:30:00Z",
            }
        }
    )


class QuotaPatchRequest(BaseModel):
    Limite_Interacciones: Optional[int] = Field(
        default=None, ge=1, description="New monthly interaction limit"
    )
    Interacciones_Restantes: Optional[int] = Field(
        default=None, ge=0, description="Override the remaining interaction count"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {"Limite_Interacciones": 100, "Interacciones_Restantes": 100}
        }
    )
