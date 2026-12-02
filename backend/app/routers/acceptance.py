"""面板验收专用接口：按装机范围检索功率采样，供形成验收引用单。"""
from __future__ import annotations

from fastapi import APIRouter, Request

from app.services.acceptance import OPEN_STATUSES
from app.store import store

router = APIRouter(prefix="/api/acceptance", tags=["面板验收"])


@router.get("/samples")
def list_samples(request: Request) -> dict[str, object]:
    """按航标编号 + 装机期（可再带板体编号）检索功率采样。

    返回每条采样的确认状态与占用情况，验收员据此挑选可引用的候选。
    """
    beacon = request.query_params.get("航标编号", "").strip()
    period = request.query_params.get("装机期", "").strip()
    panel = request.query_params.get("板体编号", "").strip()
    sheets = store.rows("acceptance")
    items = []
    for row in store.rows("power"):
        if beacon and str(row.get("航标编号", "")) != beacon:
            continue
        if period and str(row.get("装机期", "")) != period:
            continue
        if panel and str(row.get("板体编号", "")) != panel:
            continue
        occupant = next(
            (
                sheet.get("登记编号") or f"#{sheet.get('id')}"
                for sheet in sheets
                if sheet.get("status") in OPEN_STATUSES
                and row.get("登记编号") in (sheet.get("候选采样ids") or [])
            ),
            None,
        )
        items.append({
            "登记编号": row.get("登记编号"),
            "航标编号": row.get("航标编号"),
            "板体编号": row.get("板体编号"),
            "装机期": row.get("装机期"),
            "太阳能板功率": row.get("太阳能板功率"),
            "测试时刻": row.get("测试时刻"),
            "天气": row.get("天气"),
            "status": row.get("status"),
            "可用于验收": row.get("status") == "已确认" and occupant is None,
            "占用引用单": occupant or "",
        })
    return {"items": items, "total": len(items)}
