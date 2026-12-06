from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class MessageRequest(BaseModel):
    message: str = Field(
        min_length=1,
        max_length=4000,
        description="Largo del mensaje 1-4000",
    )
    thread_id: Optional[str] = Field(
        default=None,
        description="ID de la conversación para continuar existiendo",
    )
    thread_name: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=128,
        pattern="^[A-Za-z0-9-_]+$",
        description="Nombre de la conversación",
    )
    user_id: Optional[str] = Field(
        default=None,
        min_length=3,
        max_length=256,
        description=(
            "Identificador único del usuario (ej: email). Si se provee, se generará un "
            "thread_id determinístico basado en user_id + fecha, permitiendo persistencia automática."
        ),
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "message": "¿Cuántas alertas se generaron hoy?",
                "user_id": "sebastian@infostore.com",
            }
        }
    )


class ThreadCreateRequest(BaseModel):
    thread_name: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=128,
        pattern="^[A-Za-z0-9-_]+$",
        description="Optional name for the thread",
    )

    model_config = ConfigDict(
        json_schema_extra={"example": {"thread_name": "session-user-123"}}
    )


class ThreadResponse(BaseModel):
    thread_id: str = Field(description="Unique thread identifier")
    thread_name: Optional[str] = Field(default=None, description="Thread name if provided")
    created_at: datetime = Field(description="Thread creation timestamp")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "thread_id": "550e8400-e29b-41d4-a716-446655440000",
                "thread_name": "session-user-123",
                "created_at": "2024-01-14T15:30:00Z",
            }
        }
    )


class ThreadListResponse(BaseModel):
    threads: dict[str, str] = Field(
        description="Dictionary mapping thread names to thread IDs"
    )
    count: int = Field(description="Number of active threads")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "threads": {
                    "session-user-123": "550e8400-e29b-41d4-a716-446655440000",
                    "conversation-1": "660e8400-e29b-41d4-a716-446655440001",
                },
                "count": 2,
            }
        }
    )


class MessageResponse(BaseModel):
    content: str = Field(description="Response message from the chatbot")
    thread_id: str = Field(description="Thread identifier used for this message")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "content": "Se generaron 42 alertas hoy.",
                "thread_id": "550e8400-e29b-41d4-a716-446655440000",
            }
        }
    )


class StreamChunk(BaseModel):
    type: Literal["start", "token", "end", "error"] = Field(
        description="Type of stream chunk"
    )
    content: Optional[str] = Field(
        default=None, description="Content of the chunk (for token type)"
    )
    thread_id: Optional[str] = Field(
        default=None, description="Thread ID (sent with start and end types)"
    )
    error: Optional[str] = Field(
        default=None, description="Error message if type is error"
    )
    Interacciones_Restantes: Optional[int] = Field(
        default=None,
        description="Remaining interactions after this request",
    )
    Limite_Interacciones: Optional[int] = Field(
        default=None,
        description="Monthly interaction limit",
    )


class ChatMessage(BaseModel):
    type: Literal["human", "ai", "system", "tool"] = Field(
        description="Type of the message"
    )
    content: str = Field(description="Content of the message")
    timestamp: Optional[datetime] = Field(
        default=None, description="Message timestamp if available"
    )


class HistoryResponse(BaseModel):
    messages: list[ChatMessage] = Field(
        description="List of messages in chronological order"
    )
    thread_id: str = Field(description="Thread ID used for this history")
    Interacciones_Restantes: Optional[int] = Field(
        default=None,
        description="Remaining interactions available",
    )
    Limite_Interacciones: Optional[int] = Field(
        default=None,
        description="Monthly interaction limit",
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "thread_id": "550e8400...",
                "messages": [
                    {"type": "human", "content": "Hola"},
                    {"type": "ai", "content": "Hola, ¿en qué puedo ayudarte?"},
                ],
                "Interacciones_Restantes": 95,
                "Limite_Interacciones": 100,
            }
        }
    )


class HealthResponse(BaseModel):
    # "starting" added — the original Literal["healthy","unhealthy"] would raise
    # a ValidationError when the lifespan returns that value during warm-up.
    status: Literal["healthy", "unhealthy", "starting"] = Field(
        description="Health status of the service"
    )
    timestamp: datetime = Field(description="Current server timestamp")
    version: str = Field(description="API version")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "healthy",
                "timestamp": "2024-01-14T15:30:00Z",
                "version": "1.0.0",
            }
        }
    )
