from enum import Enum


class ErrorCode(str, Enum):
    THREAD_NOT_FOUND = "THREAD_NOT_FOUND"
    INVALID_MESSAGE = "INVALID_MESSAGE"
    AGENT_ERROR = "AGENT_ERROR"
    INTERNAL_ERROR = "INTERNAL_ERROR"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    QUOTA_EXCEEDED = "QUOTA_EXCEEDED"


ERROR_MESSAGES = {
    ErrorCode.THREAD_NOT_FOUND: "No se encontró un hilo (thread) con el ID o nombre especificado.",
    ErrorCode.INVALID_MESSAGE: "El mensaje proporcionado es inválido o está vacío.",
    ErrorCode.AGENT_ERROR: "Ocurrió un error al procesar tu mensaje.",
    ErrorCode.INTERNAL_ERROR: "Ocurrió un error interno en el servidor.",
    ErrorCode.VALIDATION_ERROR: "La validación de la solicitud falló.",
    ErrorCode.QUOTA_EXCEEDED: "Se ha superado la cuota mensual de interacciones con el chat. La cuota se restablecerá el primer día del mes siguiente. Si necesita aumentarlo, contacte a un administrador.",
}


API_VERSION = "1.0.0"
API_TITLE = "SQL Chatbot API"
API_DESCRIPTION = """
API para interactuar con el chatbot de monitoreo de redes.

## Características

* **Streaming**: Respuestas en tiempo real mediante Server-Sent Events
* **Threads**: Conversaciones con contexto persistente
* **Async**: Procesamiento asíncrono para mejor rendimiento

## Endpoints principales

* `POST /chat/message` - Enviar un mensaje y recibir respuesta completa
* `POST /chat/stream` - Enviar un mensaje y recibir respuesta en streaming
* `POST /threads/create` - Crear un nuevo thread de conversación
* `GET /threads/list` - Listar todos los threads activos
"""
MAX_MESSAGE_LENGTH = 4000
MAX_THREAD_NAME_LENGTH = 128
