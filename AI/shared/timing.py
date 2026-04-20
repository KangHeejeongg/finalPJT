"""
레이턴시 측정 유틸.

pipeline.py의 반복적인 perf_counter 패턴을 데코레이터와
LatencyTracker로 추출한 것.
"""

from __future__ import annotations

import functools
import time
from collections import deque
from typing import Callable


def step_banner(step: int, title: str) -> None:
    """PoC 진행 단계 배너 출력."""
    print(f"\n{'='*60}")
    print(f"  Step {step}: {title}")
    print(f"{'='*60}")


def timed(label: str) -> Callable:
    """
    함수 실행 시간을 측정하여 출력하는 데코레이터.

    사용법:
        @timed("STT 추론")
        def run_inference(audio): ...
    """
    def decorator(fn: Callable) -> Callable:
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            t0 = time.perf_counter()
            result = fn(*args, **kwargs)
            elapsed_ms = (time.perf_counter() - t0) * 1000
            print(f"  [{label}] {elapsed_ms:.1f}ms")
            return result
        return wrapper
    return decorator


def timed_async(label: str) -> Callable:
    """비동기 함수용 @timed 데코레이터."""
    def decorator(fn: Callable) -> Callable:
        @functools.wraps(fn)
        async def wrapper(*args, **kwargs):
            t0 = time.perf_counter()
            result = await fn(*args, **kwargs)
            elapsed_ms = (time.perf_counter() - t0) * 1000
            print(f"  [{label}] {elapsed_ms:.1f}ms")
            return result
        return wrapper
    return decorator


class LatencyTracker:
    """
    반복 호출 레이턴시를 누적하여 p50/p95/p99 통계를 제공한다.

    사용법:
        tracker = LatencyTracker("검색 API")
        with tracker.measure():
            result = search_gloss(word)
        tracker.report()
    """

    def __init__(self, name: str, maxlen: int = 10_000) -> None:
        self.name = name
        self._samples: deque[float] = deque(maxlen=maxlen)

    class _MeasureCtx:
        def __init__(self, tracker: "LatencyTracker") -> None:
            self._tracker = tracker
            self._t0: float = 0.0

        def __enter__(self):
            self._t0 = time.perf_counter()
            return self

        def __exit__(self, *_):
            elapsed_ms = (time.perf_counter() - self._t0) * 1000
            self._tracker._samples.append(elapsed_ms)

    def measure(self) -> "_MeasureCtx":
        return self._MeasureCtx(self)

    def report(self) -> None:
        """수집된 샘플의 p50/p95/p99 레이턴시를 출력한다."""
        if not self._samples:
            print(f"  [{self.name}] 측정 데이터 없음")
            return

        import statistics
        samples = sorted(self._samples)
        n = len(samples)

        def percentile(p: float) -> float:
            idx = int(n * p / 100)
            return samples[min(idx, n - 1)]

        print(
            f"  [{self.name}] n={n} | "
            f"p50={percentile(50):.1f}ms | "
            f"p95={percentile(95):.1f}ms | "
            f"p99={percentile(99):.1f}ms"
        )
