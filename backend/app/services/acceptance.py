"""面板验收领域服务：按装机范围引用功率采样，处理采用、复测与交付联动。

业务规则：
- 候选/补录采样必须是同一航标、同一板体、同一装机期且已确认的电源状态记录。
- 同一采样同一时间只能被一份当前有效（未交付、未撤回）的引用单占用。
- 未正式采用读数前，允许采用已核实并补到本单下的同一装机期采样。
- 读数一经采用，重送申请不得替换；已签（已交付）的验收保存实际采用的读数与额定功率。
- 采用值低于验收标准时转入待复测，达标后才允许从太阳能板申请交付。
"""
from __future__ import annotations

import re
from typing import Any

from app.services.base import BaseModuleService
from app.store import store

# 当前有效（占用采样）的引用单状态。
OPEN_STATUSES = ("草稿", "待受理", "待复测", "已采用")
# 已有采用记录、禁止重送申请替换的状态。
ADOPTED_STATUSES = ("待复测", "已采用", "已交付")


def parse_watts(text: Any) -> float | None:
    """从「30W」「21瓦」等写法里取数值。"""
    match = re.search(r"(\d+(?:\.\d+)?)", str(text or ""))
    return float(match.group(1)) if match else None


def split_candidates(text: Any) -> list[str]:
    return [token for token in re.split(r"[，,、;；\s]+", str(text or "")) if token]


def find_power_sample(registration: str) -> dict[str, Any] | None:
    return next(
        (row for row in store.rows("power") if row.get("登记编号") == registration),
        None,
    )


def format_candidates(registrations: list[str]) -> str:
    parts = []
    for registration in registrations:
        sample = find_power_sample(registration)
        if sample is None:
            parts.append(registration)
        else:
            parts.append(f"{registration}({sample.get('太阳能板功率', '')})")
    return "、".join(parts)


def sheet_ref(entry: dict[str, Any]) -> str:
    """引用单对外标识：优先登记编号，缺失时退回内部 id。"""
    return str(entry.get("登记编号") or f"#{entry.get('id')}")


class AcceptanceService(BaseModuleService):
    MODULE = "acceptance"
    ENTITY = "面板验收引用单"
    OPERATION_TERM = "提交申请"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "航标编号", "板体编号", "装机期", "额定功率", "验收标准",
        "候选采样", "采用采样", "采用读数", "实测时刻", "实测天气",
        "验收结论", "登记编号", "负责人", "附注",
    ]
    REQUIRED_FIELDS = ["航标编号", "板体编号", "装机期", "额定功率", "验收标准", "候选采样"]
    STATUS_ORDER = ["草稿", "待受理", "待复测", "已采用", "已撤回", "已交付"]
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS = ["撤回记录"]
    EDIT_MODULES = ("power", "panel")

    # ---- 登记 ----

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        entry, missing = super()._create_entry(values)
        if entry is None:
            return None, missing
        registrations = split_candidates(entry.get("候选采样"))
        entry["候选采样ids"] = registrations
        formatted = format_candidates(registrations)
        if formatted:
            entry["候选采样"] = formatted
        for field in ("采用采样", "采用读数", "实测时刻", "实测天气", "验收结论"):
            entry.setdefault(field, "")
        return entry, []

    # ---- 动作 ----

    def _run_action(
        self, entry_id: int, action: str, remark: str | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        handler = {
            "提交申请": self._submit,
            "采用读数": self._adopt,
            "撤回记录": self._withdraw,
        }.get(action)
        if handler is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        return handler(entry, remark)

    def _submit(self, entry: dict[str, Any], remark: str | None):
        status = entry.get("status")
        if status in ADOPTED_STATUSES:
            adopted = f"{entry.get('采用采样', '')} {entry.get('采用读数', '')}".strip()
            return None, f"读数已采用（{adopted}），不得被重送请求替换"
        if status == "已撤回":
            return None, "引用单已撤回，不能提交申请"
        error, _ = self._validate_candidates(entry)
        if error:
            return None, f"候选采样未通过核验：{error}"
        resent = status == "待受理"
        entry["status"] = "待受理"
        entry["pending"] = True
        entry["abnormal"] = False
        message = "验收申请已重送，等待受理" if resent else "验收申请已发出，等待受理"
        return entry, message

    def _adopt(self, entry: dict[str, Any], remark: str | None):
        status = entry.get("status")
        if status in ("已采用", "已交付"):
            adopted = f"{entry.get('采用采样', '')} {entry.get('采用读数', '')}".strip()
            return None, f"读数已采用（{adopted}），不得替换"
        if status not in ("待受理", "待复测"):
            return None, "请先提交验收申请，再采用读数"
        error, confirmed = self._validate_candidates(entry)
        if error:
            return None, f"候选采样未通过核验：{error}"
        if not confirmed:
            return None, "引用单下暂无已确认的同一装机期采样，无法采用"
        if remark and remark.strip():
            registration = remark.strip()
            if registration not in confirmed:
                return None, f"采样 {registration} 不在本单已确认候选中"
        else:
            registration = confirmed[-1]  # 默认取最新补录的已确认采样
        sample = find_power_sample(registration)
        reading = str(sample.get("太阳能板功率", ""))
        actual = parse_watts(reading)
        standard = parse_watts(entry.get("验收标准"))
        if actual is None or standard is None:
            return None, "采样读数或验收标准缺少数值，无法判定"
        passed = actual >= standard
        entry["采用采样"] = registration
        entry["采用读数"] = reading
        entry["实测时刻"] = sample.get("测试时刻", "")
        entry["实测天气"] = sample.get("天气", "")
        entry["验收结论"] = "达标" if passed else "不达标"
        if passed:
            entry["status"] = "已采用"
            entry["pending"] = True  # 待办：从太阳能板申请交付
            entry["abnormal"] = False
            self._sync_panel(entry, "可交付")
            return entry, f"已采用 {registration} 读数 {reading}，验收达标，可从太阳能板申请交付"
        entry["status"] = "待复测"
        entry["pending"] = True
        entry["abnormal"] = True
        self._sync_panel(entry, "待复测")
        return entry, f"已采用 {registration} 读数 {reading}，低于验收标准，应办复测"

    def _withdraw(self, entry: dict[str, Any], remark: str | None):
        status = entry.get("status")
        if status in ("已采用", "已交付"):
            return None, "验收已采用读数，须保存实际采用的读数和额定功率，不能撤回"
        if status == "已撤回":
            return None, "引用单已撤回"
        entry["status"] = "已撤回"
        entry["pending"] = False
        entry["abnormal"] = True
        self._sync_panel(entry, "待验收")
        return entry, f"{self.ENTITY}已撤回"

    # ---- 校验与联动 ----

    def _validate_candidates(self, entry: dict[str, Any]) -> tuple[str | None, list[str]]:
        """核对候选采样：同范围、已确认、未被其他当前有效引用单占用。"""
        registrations = entry.get("候选采样ids") or split_candidates(entry.get("候选采样"))
        if not registrations:
            return "引用单未注明候选采样", []
        problems: list[str] = []
        confirmed: list[str] = []
        for registration in registrations:
            sample = find_power_sample(registration)
            if sample is None:
                problems.append(f"{registration} 不存在")
                continue
            mismatch = next(
                (
                    field for field in ("航标编号", "板体编号", "装机期")
                    if str(sample.get(field, "")) != str(entry.get(field, ""))
                ),
                None,
            )
            if mismatch:
                problems.append(f"{registration} 的{mismatch}与本单不符，不能借用")
                continue
            if sample.get("status") != "已确认":
                problems.append(f"{registration} 尚未确认，不能作为验收依据")
                continue
            occupant = self._sample_in_use(registration, exclude=entry.get("id"))
            if occupant:
                problems.append(f"{registration} 已被引用单 {occupant} 占用")
                continue
            confirmed.append(registration)
        if problems:
            return "；".join(problems), confirmed
        return None, confirmed

    def _sample_in_use(self, registration: str, exclude: int | None = None) -> str | None:
        for row in store.rows(self.MODULE):
            if row.get("id") == exclude or row.get("status") not in OPEN_STATUSES:
                continue
            if registration in (row.get("候选采样ids") or []):
                return sheet_ref(row)
        return None

    def _sync_panel(self, entry: dict[str, Any], state: str) -> None:
        """把采用/复测结果同步到太阳能板待办。"""
        panel = next(
            (row for row in store.rows("panel") if row.get("板体编号") == entry.get("板体编号")),
            None,
        )
        if panel is None:
            return
        if state == "待验收" and panel.get("验收引用单") not in (None, "", sheet_ref(entry)):
            return  # 待办属于其他引用单，不覆盖
        panel["验收状态"] = state
        panel["验收引用单"] = "" if state == "待验收" else sheet_ref(entry)
        panel["pending"] = state in ("可交付", "待复测")
