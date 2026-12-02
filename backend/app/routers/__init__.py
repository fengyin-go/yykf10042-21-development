"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import acceptance, resource

# acceptance 的固定路径（/api/acceptance/samples）必须先于 resource 的
# /api/{module}/{entry_id} 注册，否则会被动态路径抢先匹配。
ROUTERS = [acceptance, resource]
