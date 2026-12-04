import random

from life.engine import MAX_AGE, Life, apply, choose, death_chance, end_year, new_life, stage


def test_new_life_is_reproducible_with_same_seed():
    a, b = new_life("甲", random.Random(7)), new_life("甲", random.Random(7))
    assert a == b
    assert a.age == 0 and a.alive and a.money == 0
    assert all(0 <= v <= 100 for v in (a.health, a.happiness, a.smarts))


def test_apply_clamps_stats_but_not_money():
    life = Life("乙", health=95, happiness=3)
    apply(life, {"health": 20, "happiness": -20, "money": -5000})
    assert (life.health, life.happiness, life.money) == (100, 0, -5000)


def test_stage_boundaries():
    assert [stage(a) for a in (0, 5, 6, 17, 18, 29, 30, 50, 64, 65, MAX_AGE)] == [
        "童年", "童年", "學生時期", "學生時期", "青年", "青年", "壯年", "中年", "中年", "老年", "老年"]


def test_no_death_chance_before_65_and_rises_with_age():
    assert death_chance(Life("丙", age=64, health=10)) == 0
    young, old = Life("丙", age=70, health=50), Life("丙", age=90, health=50)
    assert 0 < death_chance(young) < death_chance(old)


def test_zero_health_ends_life():
    life = Life("丁", age=30, health=0)
    end_year(life, random.Random(1))
    assert life.age == 31 and not life.alive and life.cause


def test_max_age_ends_life():
    life = Life("戊", age=MAX_AGE - 1, health=100)
    end_year(life, random.Random(1))
    assert not life.alive


def test_choose_applies_effects_and_logs_the_year():
    life = Life("己", age=20)
    event = {"event": "某事", "choices": [
        {"label": "左", "result": "好", "effects": {"health": 0, "happiness": 5, "smarts": 0, "money": 100}},
        {"label": "右", "result": "壞", "effects": {"health": 0, "happiness": -5, "smarts": 0, "money": 0}}]}
    picked = choose(life, event, 0, random.Random(1))
    assert picked["label"] == "左"
    assert life.age == 21 and life.happiness == 75 and life.money == 100
    assert life.log == [{"age": 20, "event": "某事", "choice": "左", "result": "好"}]
