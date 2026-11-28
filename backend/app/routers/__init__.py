"""业务路由汇总：专用业务路由先注册，通用模块资源路由兜底。"""
from __future__ import annotations

from app.routers import attendance, resource

ROUTERS = [attendance, resource]
