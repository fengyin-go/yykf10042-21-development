"""电源状态领域服务：功率采样按装机范围登记，确认后自动补到验收引用单。"""
from __future__ import annotations

from typing import Any

from app.services.acceptance import format_candidates, sheet_ref
from app.services.base import BaseModuleService
from app.store import store


class PowerService(BaseModuleService):
    MODULE = "power"
    ENTITY = "电源状态"
    OPERATION_TERM = "确认电源"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "航标编号", "板体编号", "装机期", "电池电压", "太阳能板功率",
        "测试时刻", "天气", "检测日期", "登记编号", "负责人", "附注",
    ]
    REQUIRED_FIELDS = ["航标编号", "板体编号", "装机期", "太阳能板功率", "测试时刻", "天气"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认电源": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
    EDIT_MODULES = ("acceptance",)

    def _run_action(
        self, entry_id: int, action: str, remark: str | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        entry, message = super()._run_action(entry_id, action, remark)
        if entry is None or action != "确认电源":
            return entry, message
        sheet = self._append_to_open_sheet(entry)
        if sheet is not None:
            message += f"；已补到引用单 {sheet_ref(sheet)} 候选采样"
        return entry, message

    def _append_to_open_sheet(self, sample: dict[str, Any]) -> dict[str, Any] | None:
        """采样确认后，补到同航标、同板体、同装机期且尚未采用读数的引用单下。"""
        for row in store.rows("acceptance"):
            if row.get("status") not in ("待受理", "待复测"):
                continue
            if any(
                str(row.get(field, "")) != str(sample.get(field, ""))
                for field in ("航标编号", "板体编号", "装机期")
            ):
                continue
            registrations = row.setdefault("候选采样ids", [])
            registration = sample.get("登记编号")
            if registration not in registrations:
                registrations.append(registration)
                row["候选采样"] = format_candidates(registrations)
            return row
        return None
