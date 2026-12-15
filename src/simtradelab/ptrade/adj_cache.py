# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2025 Kay
#
# This file is part of SimTradeLab, dual-licensed under AGPL-3.0 and a
# commercial license. See LICENSE-COMMERCIAL.md or contact kayou@duck.com
#
"""
复权因子缓存模块 - 使用Parquet格式

前复权公式：前复权价 = adj_a * 未复权价 + adj_b  (adj_a=ef_a, adj_b=ef_b)
后复权公式：后复权价 = adj_a * 未复权价 + adj_b  (adj_a/adj_b 从除权事件累积)
"""

import os

import numpy as np
import pandas as pd
from joblib import Parallel, delayed

from ..utils.perf import timer


def _adj_cache_path(data_dir: str, kind: str) -> str:
    """返回市场特定的复权因子缓存路径"""
    return os.path.join(data_dir, f"ptrade_adj_{kind}.parquet")


def _calculate_adj_factors_from_events(stock, stock_df, exrights_events):
    """从平台预计算因子构建前复权因子

    平台公式: P_adj = ef_a * P + ef_b
    直接存储 ef_a/ef_b 作为 adj_a/adj_b，避免中间除法的精度损失
    """
    if stock_df is None or stock_df.empty:
        return None

    if exrights_events is None or exrights_events.empty:
        adj_factors = pd.DataFrame(
            index=stock_df.index, columns=["adj_a", "adj_b"], dtype="float64"
        )
        adj_factors["adj_a"] = 1.0
        adj_factors["adj_b"] = 0.0
        return adj_factors

    try:
        ex_dates_dt = pd.to_datetime(exrights_events.index.tolist(), format="%Y%m%d")
        n_events = len(ex_dates_dt)

        ef_a = exrights_events['exer_forward_a'].values
        ef_b = exrights_events['exer_forward_b'].values

        # 向量化转换：[n_events] 个除权区间 + 最新区间(1.0, 0.0)
        forward_a = np.ones(n_events + 1, dtype="float64")
        forward_b = np.zeros(n_events + 1, dtype="float64")
        forward_a[:n_events] = ef_a
        forward_b[:n_events] = ef_b

        # searchsorted 将每个交易日映射到对应的除权区间
        factor_idx = np.searchsorted(ex_dates_dt.values, stock_df.index.values, side="right")

        return pd.DataFrame(
            index=stock_df.index,
            data={"adj_a": forward_a[factor_idx], "adj_b": forward_b[factor_idx]},
        )

    except (ValueError, KeyError, IndexError, pd.errors.EmptyDataError) as e:
        import logging
        logging.getLogger(__name__).error(f"计算 {stock} 前复权因子失败: {e}")
        return None


def _adj_cache_to_parquet(adj_factors_cache, cache_path):
    """将复权因子缓存保存为Parquet格式

    将 dict[str, DataFrame] 转为单个长表格式存储
    """
    if not adj_factors_cache:
        return

    rows = []
    for stock, df in adj_factors_cache.items():
        if df is not None and not df.empty:
            df_copy = df.reset_index()
            df_copy['symbol'] = stock
            rows.append(df_copy)

    if rows:
        combined = pd.concat(rows, ignore_index=True)
        combined.to_parquet(cache_path, index=False)


def _parquet_to_adj_cache(cache_path):
    """从Parquet格式加载复权因子缓存

    Returns:
        dict[str, DataFrame]: {stock: adj_factors_df}
    """
    if not os.path.exists(cache_path):
        return None

    combined = pd.read_parquet(cache_path)
    adj_factors_cache = {}

    for symbol, group in combined.groupby('symbol'):
        df = group.drop(columns=['symbol']).copy()
        if 'date' in df.columns:
            df.set_index('date', inplace=True)
        elif 'index' in df.columns:
            df.set_index('index', inplace=True)
        adj_factors_cache[symbol] = df

    return adj_factors_cache


@timer(threshold=0.1, name="perf.name.adj_pre_create")
def create_adj_pre_cache(data_context):
    """创建并保存所有股票的前复权因子缓存"""
    import logging
    logger = logging.getLogger(__name__)

    logger.info("正在创建前复权因子缓存...")
    all_stocks = list(data_context.stock_data_dict.keys())
    total_stocks = len(all_stocks)

    logger.info("  预加载股票价格数据...")
    stock_data_cache = {s: data_context.stock_data_dict.get(s) for s in all_stocks}

    logger.info("  加载除权事件数据...")
    from . import storage
    data_dir = data_context.stock_data_dict.data_dir
    num_workers = int(os.getenv("PTRADE_NUM_WORKERS", "-1"))

    try:
        exrights_results = Parallel(n_jobs=num_workers, backend="loky", verbose=0)(
            delayed(storage.load_exrights)(data_dir, stock) for stock in all_stocks
        )

        exrights_cache = {}
        for stock, exrights_full in zip(all_stocks, exrights_results):
            if exrights_full and "exrights_events" in exrights_full:
                ex_df = exrights_full["exrights_events"]
                if not ex_df.empty:
                    exrights_cache[stock] = ex_df

        logger.info(f"    已加载 {len(exrights_cache)} 只股票的除权数据")

        logger.info(f"  并行计算前复权因子({num_workers if num_workers > 0 else 'auto'} 进程)...")

        results = Parallel(n_jobs=num_workers, backend="loky", verbose=0)(
            delayed(_calculate_adj_factors_from_events)(
                stock, stock_data_cache.get(stock), exrights_cache.get(stock)
            )
            for stock in all_stocks
        )

        logger.info("  正在保存到Parquet文件...")
        adj_factors_cache = {}
        saved_count = 0
        failed_stocks = []

        for stock, adj_factors in zip(all_stocks, results):
            if adj_factors is not None:
                adj_factors_cache[stock] = adj_factors
                saved_count += 1
            else:
                failed_stocks.append(stock)

        cache_path = _adj_cache_path(data_dir, "pre")
        _adj_cache_to_parquet(adj_factors_cache, cache_path)

        file_size = os.path.getsize(cache_path) / 1024 / 1024

        logger.info("✓ 前复权因子缓存创建完成！")
        logger.info(f"  处理: {total_stocks} 只股票")
        logger.info(f"  保存: {saved_count} 只（有除权数据或价格数据）")
        if failed_stocks:
            logger.warning(f"  失败股票: {len(failed_stocks)} 只")
        logger.info(f"  文件: {cache_path} ({file_size:.1f}MB)")

    except OSError as e:
        logger.error(f"创建前复权因子缓存失败: {e}")
        raise
    except Exception as e:
        logger.error(f"创建前复权因子缓存时发生未预期错误: {e}")
        import traceback
        logger.debug(traceback.format_exc())
        raise


@timer(threshold=0.1, name="perf.name.adj_pre_load")
def load_adj_pre_cache(data_context):
    """加载前复权因子缓存

    前复权价 = adj_a * 未复权价 + adj_b
    """
    import logging
    logger = logging.getLogger(__name__)

    cache_path = _adj_cache_path(data_context.stock_data_dict.data_dir, "pre")

    if not os.path.exists(cache_path):
        try:
            create_adj_pre_cache(data_context)
        except Exception as e:
            logger.error(f"创建前复权因子缓存失败: {e}")
            raise

    logger.info("正在加载前复权因子缓存...")

    try:
        adj_factors_cache = _parquet_to_adj_cache(cache_path)

        if adj_factors_cache is None:
            raise FileNotFoundError("缓存文件为空")

        logger.info(f"✓ 前复权因子缓存加载完成！共 {len(adj_factors_cache)} 只股票")
        return adj_factors_cache

    except FileNotFoundError:
        logger.error(f"缓存文件不存在: {cache_path}")
        create_adj_pre_cache(data_context)
        return load_adj_pre_cache(data_context)
    except Exception as e:
        logger.error(f"缓存文件损坏或格式错误: {e}")
        try:
            os.remove(cache_path)
            logger.info("已删除损坏的缓存文件，重新创建...")
            create_adj_pre_cache(data_context)
            return load_adj_pre_cache(data_context)
        except OSError as remove_error:
            logger.error(f"删除损坏的缓存文件失败: {remove_error}")
            raise


def _calculate_adj_post_factors_from_events(stock, stock_df, exrights_events):
    """从除权除息事件计算后复权因子

    后复权公式: P_adj = adj_a * P + adj_b
    从历史往最新累积，上市首日 adj_a=1, adj_b=0
    """
    if stock_df is None or stock_df.empty:
        return None

    if exrights_events is None or exrights_events.empty:
        adj_factors = pd.DataFrame(
            index=stock_df.index, columns=["adj_a", "adj_b"], dtype="float64"
        )
        adj_factors["adj_a"] = 1.0
        adj_factors["adj_b"] = 0.0
        return adj_factors

    try:
        ex_dates_dt = pd.to_datetime(exrights_events.index.tolist(), format="%Y%m%d")

        allotted_ps = exrights_events["allotted_ps"].values
        bonus_ps = exrights_events["bonus_ps"].values
        rationed_ps = exrights_events["rationed_ps"].values
        rationed_px = exrights_events["rationed_px"].values

        n_events = len(allotted_ps)
        backward_a = np.ones(n_events + 1, dtype="float64")
        backward_b = np.zeros(n_events + 1, dtype="float64")

        for i in range(n_events):
            m = 1.0 + allotted_ps[i] + rationed_ps[i]
            backward_a[i + 1] = backward_a[i] * m
            backward_b[i + 1] = backward_b[i] * m + bonus_ps[i] - rationed_ps[i] * rationed_px[i]

        factor_idx = np.searchsorted(ex_dates_dt.values, stock_df.index.values, side="right")

        return pd.DataFrame(
            index=stock_df.index,
            data={"adj_a": backward_a[factor_idx], "adj_b": backward_b[factor_idx]},
        )

    except (ValueError, KeyError, IndexError, pd.errors.EmptyDataError) as e:
        import logging
        logging.getLogger(__name__).error(f"计算 {stock} 后复权因子失败: {e}")
        return None


@timer(threshold=0.1, name="perf.name.adj_post_create")
def create_adj_post_cache(data_context):
    """创建并保存所有股票的后复权因子缓存"""
    import logging
    logger = logging.getLogger(__name__)

    logger.info("正在创建后复权因子缓存...")
    all_stocks = list(data_context.stock_data_dict.keys())
    total_stocks = len(all_stocks)

    logger.info("  预加载股票价格数据...")
    stock_data_cache = {s: data_context.stock_data_dict.get(s) for s in all_stocks}

    logger.info("  加载除权事件数据...")
    from . import storage
    data_dir = data_context.stock_data_dict.data_dir
    num_workers = int(os.getenv("PTRADE_NUM_WORKERS", "-1"))

    try:
        exrights_results = Parallel(n_jobs=num_workers, backend="loky", verbose=0)(
            delayed(storage.load_exrights)(data_dir, stock) for stock in all_stocks
        )

        exrights_cache = {}
        for stock, exrights_full in zip(all_stocks, exrights_results):
            if exrights_full and "exrights_events" in exrights_full:
                ex_df = exrights_full["exrights_events"]
                if not ex_df.empty:
                    exrights_cache[stock] = ex_df

        logger.info(f"    已加载 {len(exrights_cache)} 只股票的除权数据")

        logger.info(f"  并行计算后复权因子({num_workers if num_workers > 0 else 'auto'} 进程)...")

        results = Parallel(n_jobs=num_workers, backend="loky", verbose=0)(
            delayed(_calculate_adj_post_factors_from_events)(
                stock, stock_data_cache.get(stock), exrights_cache.get(stock)
            )
            for stock in all_stocks
        )

        logger.info("  正在保存到Parquet文件...")
        adj_factors_cache = {}
        saved_count = 0
        failed_stocks = []

        for stock, adj_factors in zip(all_stocks, results):
            if adj_factors is not None:
                adj_factors_cache[stock] = adj_factors
                saved_count += 1
            else:
                failed_stocks.append(stock)

        cache_path = _adj_cache_path(data_dir, "post")
        _adj_cache_to_parquet(adj_factors_cache, cache_path)

        file_size = os.path.getsize(cache_path) / 1024 / 1024

        logger.info("✓ 后复权因子缓存创建完成！")
        logger.info(f"  处理: {total_stocks} 只股票")
        logger.info(f"  保存: {saved_count} 只（有除权数据或价格数据）")
        if failed_stocks:
            logger.warning(f"  失败股票: {len(failed_stocks)} 只")
        logger.info(f"  文件: {cache_path} ({file_size:.1f}MB)")

    except OSError as e:
        logger.error(f"创建后复权因子缓存失败: {e}")
        raise
    except Exception as e:
        logger.error(f"创建后复权因子缓存时发生未预期错误: {e}")
        import traceback
        logger.debug(traceback.format_exc())
        raise


@timer(threshold=0.1, name="perf.name.adj_post_load")
def load_adj_post_cache(data_context):
    """加载后复权因子缓存

    后复权价 = adj_a * 未复权价 + adj_b
    """
    import logging
    logger = logging.getLogger(__name__)

    cache_path = _adj_cache_path(data_context.stock_data_dict.data_dir, "post")

    if not os.path.exists(cache_path):
        try:
            create_adj_post_cache(data_context)
        except Exception as e:
            logger.error(f"创建后复权因子缓存失败: {e}")
            raise

    logger.info("正在加载后复权因子缓存...")

    try:
        adj_factors_cache = _parquet_to_adj_cache(cache_path)

        if adj_factors_cache is None:
            raise FileNotFoundError("缓存文件为空")

        logger.info(f"✓ 后复权因子缓存加载完成！共 {len(adj_factors_cache)} 只股票")
        return adj_factors_cache

    except FileNotFoundError:
        logger.error(f"缓存文件不存在: {cache_path}")
        create_adj_post_cache(data_context)
        return load_adj_post_cache(data_context)
    except Exception as e:
        logger.error(f"缓存文件损坏或格式错误: {e}")
        try:
            os.remove(cache_path)
            logger.info("已删除损坏的缓存文件，重新创建...")
            create_adj_post_cache(data_context)
            return load_adj_post_cache(data_context)
        except OSError as remove_error:
            logger.error(f"删除损坏的缓存文件失败: {remove_error}")
            raise


def create_dividend_cache(data_context):
    """按需加载分红数据

    返回: DividendLazyLoader对象，支持按需加载
    """
    return DividendLazyLoader(data_context.stock_data_dict.data_dir)


class DividendLazyLoader:
    """延迟加载分红数据 - 按股票代码按需加载"""

    def __init__(self, data_dir):
        self.data_dir = data_dir
        self._cache = {}

    def get(self, stock_code, default=None):
        """获取指定股票的分红数据"""
        if stock_code in self._cache:
            return self._cache[stock_code]

        from . import storage
        exrights_data = storage.load_exrights(self.data_dir, stock_code)

        if not exrights_data or "dividends" not in exrights_data:
            self._cache[stock_code] = default
            return default

        dividends_list = exrights_data["dividends"]
        if not dividends_list:
            self._cache[stock_code] = default
            return default

        result = {}
        for event in dividends_list:
            date_str = event["date"].replace("-", "")
            dividend = event["dividend"]
            if dividend > 0:
                result[date_str] = dividend

        self._cache[stock_code] = result if result else default
        return self._cache[stock_code]

    def __contains__(self, stock_code):
        return self.get(stock_code) is not None

    def __getitem__(self, stock_code):
        result = self.get(stock_code)
        if result is None:
            raise KeyError(stock_code)
        return result
