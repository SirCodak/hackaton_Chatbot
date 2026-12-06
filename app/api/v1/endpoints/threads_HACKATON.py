from fastapi import APIRouter, HTTPException, status

from app.api.dependencies_HACKATON import ServiceDep
from app.core.constants import ERROR_MESSAGES, ErrorCode
from app.schemas.chat import ThreadCreateRequest, ThreadListResponse, ThreadResponse

router = APIRouter()


@router.post(
    "/create",
    response_model=ThreadResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["threads"],
    summary="Create a new conversation thread",
    description="Creates a new conversation thread with optional name",
)
async def create_thread(
    request: ThreadCreateRequest,
    service: ServiceDep,
) -> ThreadResponse:
    try:
        thread_id, created_at = await service.create_thread(request.thread_name)
        return ThreadResponse(
            thread_id=thread_id,
            thread_name=request.thread_name,
            created_at=created_at,
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error_code": ErrorCode.INTERNAL_ERROR,
                "message": ERROR_MESSAGES[ErrorCode.INTERNAL_ERROR],
                "details": str(e),
            },
        )


@router.get(
    "/list",
    response_model=ThreadListResponse,
    tags=["threads"],
    summary="List all active threads",
    description="Returns a list of all active conversation threads",
)
async def list_threads(service: ServiceDep) -> ThreadListResponse:
    try:
        threads = await service.list_threads()
        return ThreadListResponse(threads=threads, count=len(threads))
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error_code": ErrorCode.INTERNAL_ERROR,
                "message": ERROR_MESSAGES[ErrorCode.INTERNAL_ERROR],
                "details": str(e),
            },
        )
