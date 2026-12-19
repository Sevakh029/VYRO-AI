from scripts.load_test_mqtt import paced_batches, timing_stats


def test_timing_records_overshoot_without_extending_window():
    events = []
    clock = [0.0]

    def sleep(delay):
        clock[0] += delay + (0.025 if not events else 0)

    batches = list(paced_batches(1550, 0.06, 0.0, sleep=sleep, clock=lambda: clock[0],
                                 timing=events))
    assert batches == [(31, False), (31, True), (31, True)]
    assert timing_stats([x[1] for x in events])["at_least_20ms"] == 1
    assert timing_stats([x[0] for x in events])["max_ms"] == 5
    assert timing_stats([]) == {"count": 0}
