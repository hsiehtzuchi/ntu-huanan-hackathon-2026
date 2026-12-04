"""人生模擬器的規則：角色狀態、套用選項效果、每年自然變化、死亡判定。全部在本機算，不連網。"""
from dataclasses import asdict, dataclass, field

STATS = ("health", "happiness", "smarts")  # 都是 0 到 100
STAT_NAMES = {"health": "健康", "happiness": "快樂", "smarts": "智力"}
MAX_AGE = 110
STAGES = ((5, "童年"), (17, "學生時期"), (29, "青年"), (49, "壯年"), (64, "中年"), (MAX_AGE, "老年"))


@dataclass
class Life:
    name: str
    age: int = 0
    health: int = 80
    happiness: int = 70
    smarts: int = 50
    money: int = 0
    alive: bool = True
    cause: str = ""  # 死因，活著時是空字串
    log: list = field(default_factory=list)  # 每年一筆 {"age", "event", "choice", "result"}

    def to_dict(self):
        d = asdict(self)
        d["stage"] = stage(self.age)
        return d


def stage(age):
    return next(name for top, name in STAGES if age <= top)


def clamp(v, lo=0, hi=100):
    return max(lo, min(hi, v))


def new_life(name, rng):
    """出生：三項能力在預設值上下隨機一點，每一世都不太一樣。"""
    return Life(
        name=name,
        health=clamp(80 + rng.randint(-15, 15)),
        happiness=clamp(70 + rng.randint(-15, 15)),
        smarts=clamp(50 + rng.randint(-25, 25)),
    )


def apply(life, effects):
    for k in STATS:
        setattr(life, k, clamp(getattr(life, k) + effects.get(k, 0)))
    life.money += effects.get("money", 0)


def death_chance(life):
    """65 歲以後每年有機會過世，越老、越不健康越高。"""
    if life.age < 65:
        return 0.0
    return min(1.0, (life.age - 65) / 100 * (1 - life.health / 100))


def end_year(life, rng):
    """選完這一年的選項之後：長一歲、身體自然老化、看會不會過世。"""
    life.age += 1
    if life.age >= 50:
        life.health = clamp(life.health - rng.randint(0, 2 + (life.age - 50) // 10))
    if life.health <= 0:
        life.alive, life.cause = False, "身體撐不住了"
    elif life.age >= MAX_AGE:
        life.alive, life.cause = False, "壽終正寢"
    elif rng.random() < death_chance(life):
        life.alive, life.cause = False, "在睡夢中安詳離世"


def choose(life, event, index, rng):
    """套用第 index 個選項，記進人生紀錄，再過完這一年。回傳那個選項。"""
    picked = event["choices"][index]
    apply(life, picked["effects"])
    life.log.append({"age": life.age, "event": event["event"], "choice": picked["label"], "result": picked["result"]})
    end_year(life, rng)
    return picked

