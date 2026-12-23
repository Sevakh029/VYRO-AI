"""Pure-Python inference for offline-trained queue-forecast decision trees."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class DecisionTreeQueueModel:
    """A small exported regression tree predicting near-future queue length."""

    horizon_s: float
    children_left: tuple[int, ...]
    children_right: tuple[int, ...]
    features: tuple[int, ...]
    thresholds: tuple[float, ...]
    values: tuple[float, ...]

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> DecisionTreeQueueModel:
        if raw.get("format_version") != 1:
            raise ValueError("unsupported timing model format_version")
        if raw.get("features") != ["queue_count", "elapsed_green_s"]:
            raise ValueError("timing model features do not match the controller contract")
        if raw.get("target") != "future_queue_count":
            raise ValueError("timing model target must be future_queue_count")

        horizon = raw.get("horizon_s")
        if (
            isinstance(horizon, bool)
            or not isinstance(horizon, (int, float))
            or not math.isfinite(horizon)
            or horizon <= 0
        ):
            raise ValueError("timing model horizon_s must be finite and positive")

        tree = raw.get("tree")
        if not isinstance(tree, Mapping):
            raise ValueError("timing model tree must be a mapping")

        def integer_nodes(name: str) -> tuple[int, ...]:
            items = tree.get(name)
            if not isinstance(items, list) or not items:
                raise ValueError(f"timing model {name} must be a non-empty list")
            if any(type(item) is not int for item in items):
                raise ValueError(f"timing model {name} must contain integers")
            return tuple(items)

        def float_nodes(name: str) -> tuple[float, ...]:
            items = tree.get(name)
            if not isinstance(items, list) or not items:
                raise ValueError(f"timing model {name} must be a non-empty list")
            if any(
                isinstance(item, bool)
                or not isinstance(item, (int, float))
                or not math.isfinite(item)
                for item in items
            ):
                raise ValueError(f"timing model {name} must contain finite numbers")
            return tuple(float(item) for item in items)

        children_left = integer_nodes("children_left")
        children_right = integer_nodes("children_right")
        features = integer_nodes("feature")
        thresholds = float_nodes("threshold")
        values = float_nodes("value")
        node_count = len(children_left)
        if any(
            len(nodes) != node_count
            for nodes in (
                children_right,
                features,
                thresholds,
                values,
            )
        ):
            raise ValueError("timing model tree arrays must have matching lengths")

        parents = [0] * node_count
        for left, right, feature in zip(
            children_left,
            children_right,
            features,
            strict=True,
        ):
            if left == -1 and right == -1:
                if feature != -2:
                    raise ValueError("timing model leaf nodes must use feature -2")
                continue
            if feature not in (0, 1):
                raise ValueError("timing model split feature must be 0 or 1")
            if left < 0 or right < 0 or left >= node_count or right >= node_count:
                raise ValueError("timing model child index is out of range")
            parents[left] += 1
            parents[right] += 1

        if parents[0] != 0 or any(parent_count != 1 for parent_count in parents[1:]):
            raise ValueError("timing model tree must be a connected binary tree")
        if any(
            (left == -1) != (right == -1)
            for left, right in zip(children_left, children_right, strict=True)
        ):
            raise ValueError("timing model leaf nodes must not have children")
        visited: set[int] = set()
        pending = [0]
        while pending:
            node = pending.pop()
            if node in visited:
                raise ValueError("timing model tree contains a cycle")
            visited.add(node)
            if children_left[node] != -1:
                pending.extend((children_left[node], children_right[node]))
        if len(visited) != node_count:
            raise ValueError("timing model tree must be connected")

        return cls(
            horizon_s=float(horizon),
            children_left=children_left,
            children_right=children_right,
            features=features,
            thresholds=thresholds,
            values=values,
        )

    def predict(self, queue_count: float, elapsed_green_s: float) -> float:
        """Predict queue length after the configured horizon from observed inputs."""
        for name, value in (
            ("queue_count", queue_count),
            ("elapsed_green_s", elapsed_green_s),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value < 0
            ):
                raise ValueError(f"{name} must be finite and non-negative")

        features = (float(queue_count), float(elapsed_green_s))
        node = 0
        for _ in range(len(self.children_left)):
            left = self.children_left[node]
            right = self.children_right[node]
            if left == -1:
                return max(self.values[node], 0.0)
            node = (
                left
                if features[self.features[node]] <= self.thresholds[node]
                else right
            )
        raise ValueError("timing model tree contains a cycle")
