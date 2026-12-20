from dataclasses import dataclass


@dataclass(frozen=True)
class Rules:
    min_warning: int
    max_damage: int
    max_active_ms: int
    max_simultaneous: int
    max_burst: int


RULES = {
    "easy": Rules(900, 20, 2000, 2, 35),
    "normal": Rules(600, 35, 3000, 3, 60),
    "hard": Rules(350, 50, 5000, 5, 85),
}


@dataclass(frozen=True)
class Resolution:
    grid_px: int = 18
    step_ms: int = 110
    max_states: int = 500_000
    max_seconds: float = 4.0


MAX_BYTES = 32768
