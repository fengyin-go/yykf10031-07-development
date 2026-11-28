"""批量学员签到端到端场景：按实际签到批量入账、幂等重报、补记与课次核实。"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services import service_for
from app.services.attendance import attendance_service
from app.store import store


def _find_id(module: str, name_field: str, name: str) -> int:
    row = next(r for r in store.rows(module) if r.get(name_field) == name)
    return int(row["id"])


class TestBatchAttendanceScenario:
    """竹簧磨边课批量签到的完整业务叙事。"""

    def test_batch_submit_returns_per_person_receipts(self):
        """整批提交后可查到逐人办理结果：张可入账、周平挂起、赵青未出席。"""
        activity_id = _find_id("teaching_activity", "活动主题", "竹簧磨边课")
        zhang = _find_id("young_talent", "学员姓名", "张可")
        zhou = _find_id("young_talent", "学员姓名", "周平")
        zhao = _find_id("young_talent", "学员姓名", "赵青")

        result = attendance_service.submit_batch(
            activity_id,
            [
                {"student_id": zhang, "student_name": "张可", "attended": True},
                {"student_id": zhou, "student_name": "周平", "attended": True},
                {"student_id": zhao, "student_name": "赵青", "attended": False},
            ],
            client_token="bamboo-batch-1",
        )

        assert result["ok"] is True
        assert result["duplicated"] is False
        sheet = result["sheet"]
        receipts = {r["student_name"]: r for r in sheet["receipts"]}
        assert set(receipts) == {"张可", "周平", "赵青"}

        # 张可在班且实际出席 → 入账1个有效课次
        assert receipts["张可"]["status"] == "已入账"
        assert receipts["张可"]["lesson_count"] == 1
        # 周平换班未确认 → 资格不符，暂不入账
        assert receipts["周平"]["status"] == "资格不符"
        assert receipts["周平"]["lesson_count"] == 0
        assert "换班" in receipts["周平"]["eligibility_note"]
        # 赵青明确没到 → 未出席，不计课次
        assert receipts["赵青"]["status"] == "未出席"
        assert receipts["赵青"]["lesson_count"] == 0

        # 青年培养只能使用实际有效的出席记录
        assert store.find("young_talent", zhang)["有效课次"] == 1
        assert store.find("young_talent", zhou)["有效课次"] == 0
        assert store.find("young_talent", zhao)["有效课次"] == 0

    def test_every_receipt_links_to_first_acceptance_number(self):
        """每名学员的回执都关联同一张签到单的第一次受理编号。"""
        activity_id = _find_id("teaching_activity", "活动主题", "竹簧磨边课")
        sheets = attendance_service.list_for_activity(activity_id)
        assert len(sheets) == 1
        sheet = sheets[0]
        sheet_no = sheet["sheet_no"]
        for receipt in sheet["receipts"]:
            assert receipt["receipt_no"].startswith(sheet_no)

    def test_duplicate_submit_is_idempotent_after_disconnect(self):
        """断线后重复提交同一张签到单：受理编号与回执不变，不重复入账。"""
        activity_id = _find_id("teaching_activity", "活动主题", "竹簧磨边课")
        zhang = _find_id("young_talent", "学员姓名", "张可")
        zhou = _find_id("young_talent", "学员姓名", "周平")
        zhao = _find_id("young_talent", "学员姓名", "赵青")

        first = attendance_service.list_for_activity(activity_id)[0]
        first_no = first["sheet_no"]

        # 带原 token 重报
        retried = attendance_service.submit_batch(
            activity_id,
            [
                {"student_id": zhang, "student_name": "张可", "attended": True},
                {"student_id": zhou, "student_name": "周平", "attended": True},
                {"student_id": zhao, "student_name": "赵青", "attended": False},
            ],
            client_token="bamboo-batch-1",
        )
        assert retried["duplicated"] is True
        assert retried["sheet"]["sheet_no"] == first_no

        # 无 token、仅靠报文指纹重报同样幂等
        retried2 = attendance_service.submit_batch(
            activity_id,
            [
                {"student_id": zhang, "student_name": "张可", "attended": True},
                {"student_id": zhou, "student_name": "周平", "attended": True},
                {"student_id": zhao, "student_name": "赵青", "attended": False},
            ],
        )
        assert retried2["duplicated"] is True
        assert retried2["sheet"]["sheet_no"] == first_no

        # 重新进入活动工作台打开出席列表，仍只有一张签到单
        sheets = attendance_service.list_for_activity(activity_id)
        assert len(sheets) == 1
        assert sheets[0]["sheet_no"] == first_no

        # 课次没有被重复计入
        assert store.find("young_talent", zhang)["有效课次"] == 1

    def test_assessor_can_verify_available_lesson_during_pending_transfer(self):
        """换班未确认期间考核员核实：张可已有可用课次，周平、赵青为零。"""
        zhang = _find_id("young_talent", "学员姓名", "张可")
        zhou = _find_id("young_talent", "学员姓名", "周平")
        zhao = _find_id("young_talent", "学员姓名", "赵青")

        ledger = attendance_service.student_ledger(zhang)
        assert ledger["ok"] is True
        assert ledger["有效课次"] == 1
        assert any(r["status"] == "已入账" for r in ledger["receipts"])

        assert attendance_service.student_ledger(zhou)["有效课次"] == 0
        assert attendance_service.student_ledger(zhao)["有效课次"] == 0

    def test_supplement_after_transfer_confirmation(self):
        """保护单位确认转班后，老师在原签到单只为周平补记，不重录张可。"""
        activity_id = _find_id("teaching_activity", "活动主题", "竹簧磨边课")
        zhang = _find_id("young_talent", "学员姓名", "张可")
        zhou = _find_id("young_talent", "学员姓名", "周平")
        sheet_no = attendance_service.list_for_activity(activity_id)[0]["sheet_no"]

        young_service = service_for("young_talent")
        entry, message = young_service.confirm_transfer(zhou)
        assert entry is not None
        assert entry["班籍状态"] == "在班"
        assert "确认" in message

        result = attendance_service.supplement(
            sheet_no,
            [{"student_id": zhou, "student_name": "周平", "attended": True}],
        )
        assert result["ok"] is True
        assert result["sheet"]["sheet_no"] == sheet_no

        # 原签到单保留全部历史回执，周平新增一条入账回执，张可未被重录
        names = [r["student_name"] for r in result["sheet"]["receipts"]]
        assert names.count("张可") == 1
        zhou_receipts = [r for r in result["sheet"]["receipts"] if r["student_name"] == "周平"]
        assert len(zhou_receipts) == 2
        assert zhou_receipts[-1]["status"] == "已入账"
        assert zhou_receipts[-1]["receipt_no"].startswith(sheet_no)

        assert store.find("young_talent", zhou)["有效课次"] == 1
        # 张可课次仍为1，补记不影响其台账
        assert store.find("young_talent", zhang)["有效课次"] == 1

    def test_same_name_second_activity_counts_separately(self):
        """再登记一场同名课并为张可签到：两场各计一次；赵青两场都缺席仍为零。"""
        first_activity_id = _find_id("teaching_activity", "活动主题", "竹簧磨边课")
        zhang = _find_id("young_talent", "学员姓名", "张可")
        zhao = _find_id("young_talent", "学员姓名", "赵青")

        # 登记第二场同名课
        second, missing = service_for("teaching_activity").create_entry({
            "活动主题": "竹簧磨边课",
            "主讲传承人": "蒋师傅",
            "参训人数": "2人",
            "活动日期": "2026-08-27",
            "活动地点": "邵阳竹簧工坊",
            "教学内容": "竹簧磨边实操（第二场）",
            "成果形式": "磨边竹簧坯件",
        })
        assert not missing
        second_activity_id = int(second["id"])

        result = attendance_service.submit_batch(
            second_activity_id,
            [
                {"student_id": zhang, "student_name": "张可", "attended": True},
                {"student_id": zhao, "student_name": "赵青", "attended": False},
            ],
            client_token="bamboo-batch-2",
        )
        assert result["ok"] is True
        receipts = {r["student_name"]: r for r in result["sheet"]["receipts"]}
        assert receipts["张可"]["status"] == "已入账"
        assert receipts["赵青"]["status"] == "未出席"

        # 两场同名活动各计一次 → 张可2次；赵青两场都没出席 → 仍为0
        assert store.find("young_talent", zhang)["有效课次"] == 2
        assert store.find("young_talent", zhao)["有效课次"] == 0

        # 两场活动各自独立的出席列表与受理编号
        first_sheets = attendance_service.list_for_activity(first_activity_id)
        second_sheets = attendance_service.list_for_activity(second_activity_id)
        assert len(first_sheets) == 1
        assert len(second_sheets) == 1
        assert first_sheets[0]["sheet_no"] != second_sheets[0]["sheet_no"]

        ledger = attendance_service.student_ledger(zhang)
        assert ledger["credited_activity_count"] == 2
        assert len([r for r in ledger["receipts"] if r["status"] == "已入账"]) == 2

    def test_unknown_student_receipt_does_not_post(self):
        """非在册人员也有逐人回执，但不会入账。"""
        activity_id = _find_id("teaching_activity", "活动主题", "竹簧磨边课")
        result = attendance_service.submit_batch(
            activity_id,
            [{"student_name": "不存在的学员", "attended": True}],
            client_token="bamboo-unknown-1",
        )
        assert result["ok"] is True
        receipt = result["sheet"]["receipts"][0]
        assert receipt["status"] == "人员不存在"
        assert receipt["lesson_count"] == 0
