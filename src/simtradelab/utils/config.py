# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2025 Kay
#
# This file is part of SimTradeLab, dual-licensed under AGPL-3.0 and a
# commercial license. See LICENSE-COMMERCIAL.md or contact kayou@duck.com
#
"""
全局配置管理
"""

from __future__ import annotations


class Config:
    """全局配置单例"""
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    @property
    def data_path(self):
        """数据路径（自动转换为绝对路径）"""
        from .paths import get_data_path
        return str(get_data_path())


# 全局配置实例
config = Config()
