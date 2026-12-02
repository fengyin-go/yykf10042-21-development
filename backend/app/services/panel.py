"""太阳能板领域服务：验收结果同步到待办，达标后从这里申请交付。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class PanelService(BaseModuleService):
    MODULE = "panel"
    ENTITY = "太阳能板"
    OPERATION_TERM = "确认面板"
    ACTION_HOLD = None
    LIST_FIELDS = ["板体编号", "额定功率", "清洁日期", "转换效率", "验收状态", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["板体编号", "额定功率", "清洁日期"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认面板": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
    EDIT_MODULES = ("acceptance",)

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        entry, missing = super()._create_entry(values)
        if entry is not None and not entry.get("验收状态"):
            entry["验收状态"] = "待验收"
        return entry, missing

    def _run_action(
        self, entry_id: int, action: str, remark: str | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        if action != "申请交付":
            return super()._run_action(entry_id, action, remark)
        return self._deliver(entry_id)

    def _deliver(self, entry_id: int) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        state = entry.get("验收状态") or "待验收"
        if state == "已交付":
            return None, "该太阳能板已交付"
        if state == "待复测":
            return None, "实际值不达标，应办复测，暂不能交付"
        if state != "可交付":
            return None, "尚无达标验收，不能申请交付"
        sheet = next(
            (
                row for row in store.rows("acceptance")
                if row.get("板体编号") == entry.get("板体编号")
                and row.get("status") == "已采用"
            ),
            None,
        )
        if sheet is None:
            return None, "未找到已采用的验收引用单，不能交付"
        sheet["status"] = "已交付"
        sheet["pending"] = False
        entry["验收状态"] = "已交付"
        entry["pending"] = False
        return entry, f"太阳能板已交付，本次采用 {sheet.get('采用采样')} 读数 {sheet.get('采用读数')}"
