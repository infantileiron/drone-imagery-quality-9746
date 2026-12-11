"""4 人并发验片的预演调度与回执时延统计。

验片人提交一批验片单后阻塞等回执，记录每次等待时长；整批结束后取第 95
百分位（nearest-rank 法），题面要求该值至多 120 毫秒。
"""

import math
import statistics
import time
from concurrent.futures import ThreadPoolExecutor


def percentile_95(samples_ms):
    """第 95 百分位，nearest-rank：ceil(0.95 * n) 位置的样本。"""
    if not samples_ms:
        raise ValueError("没有等待样本，无法计算百分位")
    ordered = sorted(samples_ms)
    rank = max(1, math.ceil(0.95 * len(ordered)))
    return ordered[rank - 1]


def concurrent_rehearsal(service, actor, sheet_batches, *, workers=4,
                         rule_code="trial", idempotency_prefix=None):
    """并发跑预演，返回每个验片人的结果、等待毫秒数和 p95。

    sheet_batches 是按验片人切好的验片单批次；每个 worker 独立计时等回执。
    """
    if workers < 1:
        raise ValueError("并发人数至少为 1")

    def run(index, sheets):
        key = None if idempotency_prefix is None else f"{idempotency_prefix}-{index}"
        start = time.perf_counter()
        result = service.rehearse(actor, sheets, rule_code=rule_code,
                                  idempotency_key=key)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return {"worker": index, "result": result, "wait_ms": elapsed_ms}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        outcomes = list(pool.map(lambda pair: run(pair[0], pair[1]),
                                 enumerate(sheet_batches)))

    waits = [item["wait_ms"] for item in outcomes]
    return {
        "workers": workers,
        "submissions": len(outcomes),
        "waits_ms": waits,
        "p95_wait_ms": percentile_95(waits),
        "limit_ms": 120,
        "within_limit": percentile_95(waits) <= 120,
        "outcomes": outcomes,
    }


def split_per_tree_sheets(sheets, workers=4):
    """把北园 80 张一树一单加南园 1 张，尽量均分给 4 名验片人。"""
    if workers < 1:
        raise ValueError("并发人数至少为 1")
    buckets = [[] for _ in range(workers)]
    for index, sheet in enumerate(sheets):
        buckets[index % workers].append(sheet)
    return [bucket for bucket in buckets if bucket]


def summarize_waits(waits_ms):
    return {
        "samples": len(waits_ms),
        "min_ms": min(waits_ms),
        "median_ms": statistics.median(waits_ms),
        "p95_ms": percentile_95(waits_ms),
        "max_ms": max(waits_ms),
    }
