from vyro_controller import HELD_OUT_SEEDS, TUNING_SEEDS


def test_mvp_tuning_seeds_match_the_plan() -> None:
    assert TUNING_SEEDS == tuple(range(100, 110))
    assert set(TUNING_SEEDS).isdisjoint(HELD_OUT_SEEDS)


def test_final_held_out_seeds_match_the_plan() -> None:
    assert HELD_OUT_SEEDS == tuple(range(1000, 1020))

