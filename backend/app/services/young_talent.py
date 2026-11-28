"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class YoungTalentService(BaseModuleService):
    MODULE = "young_talent"
    ENTITY = "学员"
    OPERATION_TERM = "审核考核"
    LIST_FIELDS = ["学员姓名", "学习项目", "指导教师", "入学日期", "学习进度", "考核结果", "结业状态", "班籍状态", "有效课次", "备注说明"]
    REQUIRED_FIELDS = ["学员姓名", "学习项目", "指导教师"]
    STATUS_ORDER = ["草稿", "学习中", "待考核", "已结业"]
    ACTION_RULES = {"审核考核": "已结业", "延期学习": "学习中", "结业颁证": "已结业"}
    NEGATIVE_ACTIONS = []

    def confirm_transfer(
        self, entry_id: int, target_teacher: str | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        """保护单位确认学员换班：班籍状态恢复为在班，此后签到可正常入账。"""
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        entry["班籍状态"] = "在班"
        if target_teacher and str(target_teacher).strip():
            entry["指导教师"] = str(target_teacher).strip()
        note = f"换班申请已由保护单位确认，学员「{entry.get('学员姓名', '')}」恢复在班"
        remark = str(entry.get("备注说明", "") or "")
        entry["备注说明"] = f"{remark}; {note}" if remark else note
        return entry, note
