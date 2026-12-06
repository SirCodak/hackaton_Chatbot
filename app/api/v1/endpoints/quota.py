import asyncio

from fastapi import APIRouter, HTTPException, status

from app.api.dependencies import QuotaServiceDep
from app.core.constants import ERROR_MESSAGES, ErrorCode
from app.schemas.quota import QuotaPatchRequest, QuotaResponse

router = APIRouter()


@router.get(
    "",
    response_model=QuotaResponse,
    tags=["quota"],
    summary="Get global quota",
    description="Returns the current global monthly interaction quota.",
)
async def get_quota(quota: QuotaServiceDep) -> QuotaResponse:
    row = await asyncio.to_thread(quota.get_quota)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error_code": ErrorCode.INTERNAL_ERROR,
                "message": "Global quota record not found. The service may still be initializing.",
            },
        )
    return QuotaResponse(**row)


@router.patch(
    "",
    response_model=QuotaResponse,
    tags=["quota"],
    summary="Update global quota",
    description="Override the global interaction limit and/or remaining count.",
)
async def patch_quota(
    body: QuotaPatchRequest,
    quota: QuotaServiceDep,
) -> QuotaResponse:
    if body.Limite_Interacciones is None and body.Interacciones_Restantes is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error_code": ErrorCode.VALIDATION_ERROR,
                "message": "Provide at least one of: Limite_Interacciones, Interacciones_Restantes.",
            },
        )
    await asyncio.to_thread(
        quota.update_quota,
        body.Limite_Interacciones,
        body.Interacciones_Restantes,
    )
    row = await asyncio.to_thread(quota.get_quota)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error_code": ErrorCode.INTERNAL_ERROR,
                "message": "Global quota record not found.",
            },
        )
    return QuotaResponse(**row)
