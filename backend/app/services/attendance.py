"""批量学员签到领域服务。

业务定位：
- 传习活动审核只能按主讲教师粗粒度追加学员进度，无法反映实际出席。
- 本服务按老师核实过的签到单做逐人批量入账，只有「资格校验通过且实际出席」
  的学员才形成有效课次，供青年培养审核考核时核实使用。

关键规则：
- 一张签到单受理后获得唯一受理编号（sheet_no），每名学员的回执都关联该编号。
- 断线重复提交按 client_token 或报文指纹幂等返回首次受理的签到单，不重复入账。
- 换班未确认（班籍状态非「在班」）的学员签到暂不入账；转班确认后可在原签到单
  上补记，无需重录其他学员。
- 有效课次按活动（签到单）去重统计，同一活动补记不会重复计次。
"""
from __future__ import annotations

import datetime
import hashlib
from typing import Any

from app.store import store

# 青年培养学员默认班籍状态：未显式登记班籍时视为在班
DEFAULT_CLASS_STATUS = "在班"
# 一次签到对应一个有效课次
LESSON_PER_ATTENDANCE = 1


class AttendanceService:
    """签到单登记、幂等受理、补记与课次核实服务（进程内登记台账）。"""

    def __init__(self) -> None:
        # 签到单台账，每项为一张签到单（含逐人回执）
        self._sheets: list[dict[str, Any]] = []
        # 幂等键（client_token 或报文指纹）→ 受理编号
        self._token_index: dict[str, str] = {}
        self._seq = 0

    # ── 基础工具 ─────────────────────────────────────────────────

    @staticmethod
    def _now() -> str:
        return datetime.datetime.now().isoformat(timespec="seconds")

    def _next_sheet_no(self) -> str:
        """生成签到单受理编号，例如 QD-20261128-001。"""
        self._seq += 1
        today = datetime.date.today().isoformat().replace("-", "")
        return f"QD-{today}-{self._seq:03d}"

    @staticmethod
    def _fingerprint(activity_id: int, entries: list[dict[str, Any]]) -> str:
        """对同一活动同一批签到报文计算指纹，用于断线重报的幂等识别。"""
        normalized = (
            int(activity_id),
            [
                (
                    entry.get("student_id"),
                    str(entry.get("student_name") or "").strip(),
                    bool(entry.get("attended")),
                )
                for entry in entries
            ],
        )
        digest = hashlib.sha256(repr(normalized).encode("utf-8")).hexdigest()
        return digest[:16]

    @staticmethod
    def _find_student(
        student_id: int | None, student_name: str | None
    ) -> dict[str, Any] | None:
        rows = store.rows("young_talent")
        if student_id is not None:
            for row in rows:
                if int(row.get("id", 0)) == int(student_id):
                    return row
        name = (student_name or "").strip()
        if name:
            for row in rows:
                if str(row.get("学员姓名", "")).strip() == name:
                    return row
        return None

    @staticmethod
    def _check_eligibility(
        student: dict[str, Any], activity: dict[str, Any]
    ) -> tuple[bool, str]:
        """逐条校验参训资格：师生关系匹配且班籍状态为在班。"""
        teacher = str(activity.get("主讲传承人", "")).strip()
        instructor = str(student.get("指导教师", "")).strip()
        if teacher and instructor and teacher not in instructor and instructor not in teacher:
            return False, f"指导教师「{instructor}」与活动主讲「{teacher}」不一致，无参训资格"

        class_status = str(student.get("班籍状态", DEFAULT_CLASS_STATUS)).strip() or DEFAULT_CLASS_STATUS
        if class_status != DEFAULT_CLASS_STATUS:
            return False, f"班籍状态为「{class_status}」，换班申请尚未经保护单位确认，暂不入账"
        return True, "参训资格校验通过"

    def _process_entry(
        self, activity: dict[str, Any], entry: dict[str, Any], receipt_no: str
    ) -> dict[str, Any]:
        """办理单条签到，返回该学员的逐人办理回执。"""
        student_id = entry.get("student_id")
        student_name = str(entry.get("student_name") or "").strip()
        attended = bool(entry.get("attended"))
        receipt: dict[str, Any] = {
            "receipt_no": receipt_no,
            "student_id": student_id,
            "student_name": student_name,
            "attended": attended,
            "eligible": False,
            "eligibility_note": "",
            "status": "",
            "lesson_count": 0,
            "message": "",
            "recorded_at": self._now(),
        }

        student = self._find_student(student_id, student_name)
        if student is None:
            receipt.update({
                "status": "人员不存在",
                "message": f"青年培养档案查无学员「{student_name}」，未入账",
            })
            return receipt

        receipt["student_id"] = int(student.get("id", 0))
        receipt["student_name"] = str(student.get("学员姓名", student_name))
        eligible, note = self._check_eligibility(student, activity)
        receipt["eligible"] = eligible
        receipt["eligibility_note"] = note

        if not eligible:
            receipt.update({
                "status": "资格不符",
                "message": f"{note}，本次签到暂不入账",
            })
            return receipt
        if not attended:
            receipt.update({
                "status": "未出席",
                "message": "学员实际未到课，不计有效课次",
            })
            return receipt

        receipt.update({
            "status": "已入账",
            "lesson_count": LESSON_PER_ATTENDANCE,
            "message": "实际出席且资格校验通过，已形成1个有效课次",
        })
        return receipt

    def _sync_lesson_counts(self) -> None:
        """依据签到台账重算每名学员的有效课次（按活动去重，补记不重复计次）。"""
        rows = store.rows("young_talent")
        for row in rows:
            row["有效课次"] = 0
        for sheet in self._sheets:
            credited_student_ids = {
                receipt["student_id"]
                for receipt in sheet["receipts"]
                if receipt.get("lesson_count", 0) > 0 and receipt.get("student_id") is not None
            }
            for student_id in credited_student_ids:
                student = store.find("young_talent", int(student_id))
                if student is not None:
                    student["有效课次"] = int(student.get("有效课次", 0)) + 1

    # ── 对外办理能力 ─────────────────────────────────────────────

    def submit_batch(
        self,
        activity_id: int,
        entries: list[dict[str, Any]],
        client_token: str | None = None,
    ) -> dict[str, Any]:
        """批量受理一场活动的学员签到，返回逐人办理结果。"""
        activity = store.find("teaching_activity", int(activity_id))
        if activity is None:
            return {"ok": False, "message": f"传习活动 {activity_id} 不存在，无法受理签到"}
        if not entries:
            return {"ok": False, "message": "签到名单为空，无需批量受理"}

        fingerprint = self._fingerprint(int(activity_id), entries)
        idem_key = (client_token or "").strip() or fingerprint

        # 断线重复提交：直接返回第一次受理的签到单与原回执
        existing_no = self._token_index.get(idem_key) or self._token_index.get(fingerprint)
        if existing_no:
            sheet = next(item for item in self._sheets if item["sheet_no"] == existing_no)
            return {
                "ok": True,
                "duplicated": True,
                "message": "该签到单已受理，返回首次受理编号与原逐人回执，未重复入账",
                "sheet": sheet,
            }

        sheet_no = self._next_sheet_no()
        receipts: list[dict[str, Any]] = []
        for index, entry in enumerate(entries, start=1):
            receipt_no = f"{sheet_no}-R{index:02d}"
            receipts.append(self._process_entry(activity, entry, receipt_no))

        sheet = {
            "sheet_no": sheet_no,
            "activity_id": int(activity_id),
            "activity_theme": activity.get("活动主题", ""),
            "teacher": activity.get("主讲传承人", ""),
            "client_token": idem_key,
            "submitted_at": self._now(),
            "receipts": receipts,
        }
        self._sheets.append(sheet)
        self._token_index[idem_key] = sheet_no
        self._token_index[fingerprint] = sheet_no
        self._sync_lesson_counts()

        credited = sum(1 for receipt in receipts if receipt["status"] == "已入账")
        return {
            "ok": True,
            "duplicated": False,
            "message": f"签到单 {sheet_no} 已受理：{len(receipts)} 人逐人办理，{credited} 人入账有效课次",
            "sheet": sheet,
        }

    def supplement(
        self,
        sheet_no: str,
        entries: list[dict[str, Any]],
        client_token: str | None = None,
    ) -> dict[str, Any]:
        """在已受理的签到单上为个别学员补记（如转班确认后），不动其他学员原回执。"""
        sheet = next((item for item in self._sheets if item["sheet_no"] == sheet_no), None)
        if sheet is None:
            return {"ok": False, "message": f"签到单 {sheet_no} 不存在，无法补记"}
        if not entries:
            return {"ok": False, "message": "补记名单为空，无需办理"}

        fingerprint = self._fingerprint(sheet["activity_id"], entries)
        idem_key = (client_token or "").strip() or f"supplement:{sheet_no}:{fingerprint}"
        if idem_key in self._token_index or f"supplement:{sheet_no}:{fingerprint}" in self._token_index:
            return {
                "ok": True,
                "duplicated": True,
                "message": "该补记已受理，返回原签到单，未重复入账",
                "sheet": sheet,
            }

        activity = store.find("teaching_activity", sheet["activity_id"])
        if activity is None:
            return {"ok": False, "message": "签到单关联的传习活动已不存在"}

        start = len(sheet["receipts"]) + 1
        new_receipts: list[dict[str, Any]] = []
        for offset, entry in enumerate(entries):
            receipt_no = f"{sheet_no}-R{start + offset:02d}"
            new_receipts.append(self._process_entry(activity, entry, receipt_no))
        sheet["receipts"].extend(new_receipts)
        self._token_index[idem_key] = sheet_no
        self._token_index[f"supplement:{sheet_no}:{fingerprint}"] = sheet_no
        self._sync_lesson_counts()

        credited = sum(1 for receipt in new_receipts if receipt["status"] == "已入账")
        return {
            "ok": True,
            "duplicated": False,
            "message": f"已在签到单 {sheet_no} 补记 {len(new_receipts)} 人，{credited} 人入账，原有回执保持不变",
            "sheet": sheet,
        }

    def list_for_activity(self, activity_id: int) -> list[dict[str, Any]]:
        """打开活动工作台的学员出席列表：返回该活动每张签到单及逐人回执。"""
        return [
            sheet for sheet in self._sheets
            if sheet["activity_id"] == int(activity_id)
        ]

    def student_ledger(self, student_id: int) -> dict[str, Any]:
        """考核员核实学员签到是否已形成可用课次。"""
        student = store.find("young_talent", int(student_id))
        if student is None:
            return {"ok": False, "message": f"学员 {student_id} 不存在"}

        receipts: list[dict[str, Any]] = []
        credited_activity_ids: set[int] = set()
        for sheet in self._sheets:
            for receipt in sheet["receipts"]:
                if receipt.get("student_id") != int(student_id):
                    continue
                receipts.append({
                    "sheet_no": sheet["sheet_no"],
                    "activity_id": sheet["activity_id"],
                    "activity_theme": sheet["activity_theme"],
                    **receipt,
                })
                if receipt.get("lesson_count", 0) > 0:
                    credited_activity_ids.add(sheet["activity_id"])

        return {
            "ok": True,
            "student_id": int(student_id),
            "student_name": student.get("学员姓名", ""),
            "有效课次": int(student.get("有效课次", 0)),
            "credited_activity_count": len(credited_activity_ids),
            "receipts": receipts,
        }


# 单例：与内存仓库同级的进程内签到台账
attendance_service = AttendanceService()
