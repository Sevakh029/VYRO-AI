import math
from threading import Lock


class LatencyHistogram:
    def __init__(self, bucket_ms: int = 100) -> None:
        if bucket_ms <= 0:
            raise ValueError("bucket_ms must be positive")
        self.bucket_ms = bucket_ms
        self._count = 0
        self._total_ms = 0.0
        self._buckets: dict[int, int] = {}
        self._lock = Lock()

    def record_seconds(self, latency_s: float) -> None:
        if not math.isfinite(latency_s) or latency_s < 0:
            raise ValueError("latency must be finite and non-negative")
        latency_ms = latency_s * 1000.0
        bucket = int(latency_ms // self.bucket_ms) * self.bucket_ms
        with self._lock:
            self._count += 1
            self._total_ms += latency_ms
            self._buckets[bucket] = self._buckets.get(bucket, 0) + 1

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            count = self._count
            total_ms = self._total_ms
            bucket_counts = dict(self._buckets)
        buckets = {
            f"{bucket}-{bucket + self.bucket_ms}ms": bucket_counts[bucket]
            for bucket in sorted(bucket_counts)
        }
        return {
            "count": count,
            "mean_ms": total_ms / count if count else 0.0,
            "buckets": buckets,
        }
