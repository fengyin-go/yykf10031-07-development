"""批量学员签到接口：签到单批量受理、幂等重报、补记与课次核实。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from app.schemas import BatchAttendancePayload, ConfirmTransferPayload
from app.services.attendance import attendance_service
from app.services import service_for

router = APIRouter(prefix="/api", tags=["批量学员签到"])


@router.post("/teaching_activity/{activity_id}/attendance")
def submit_batch_attendance(
    activity_id: int, payload: BatchAttendancePayload
) -> dict[str, Any]:
    """老师提交整批签到：逐人校验资格并返回逐人办理回执。"""
    entries = [entry.model_dump() for entry in payload.entries]
    result = attendance_service.submit_batch(
        activity_id, entries, client_token=payload.client_token
    )
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result["message"])
    return result


@router.get("/teaching_activity/{activity_id}/attendance")
def list_activity_attendance(activity_id: int) -> dict[str, Any]:
    """活动工作台的学员出席列表：每人的回执关联签到单受理编号。"""
    sheets = attendance_service.list_for_activity(activity_id)
    return {"activity_id": activity_id, "sheets": sheets, "total": len(sheets)}


@router.post("/attendance/{sheet_no}/supplement")
def supplement_attendance(
    sheet_no: str, payload: BatchAttendancePayload
) -> dict[str, Any]:
    """在原签到单上为个别学员补记（如转班确认后），不重录其他学员。"""
    entries = [entry.model_dump() for entry in payload.entries]
    result = attendance_service.supplement(
        sheet_no, entries, client_token=payload.client_token
    )
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result["message"])
    return result


@router.get("/young_talent/{student_id}/attendance")
def student_attendance_ledger(student_id: int) -> dict[str, Any]:
    """考核员核实学员签到是否已形成可用（有效）课次。"""
    result = attendance_service.student_ledger(student_id)
    if not result.get("ok"):
        raise HTTPException(status_code=404, detail=result["message"])
    return result


@router.post("/young_talent/{student_id}/confirm-transfer")
def confirm_student_transfer(
    student_id: int, payload: ConfirmTransferPayload
) -> dict[str, Any]:
    """保护单位确认学员换班，恢复在班资格。"""
    service = service_for("young_talent")
    entry, message = service.confirm_transfer(student_id, payload.target_teacher)
    if entry is None:
        raise HTTPException(status_code=404, detail=message)
    return {"ok": True, "message": message, "entry": entry}
