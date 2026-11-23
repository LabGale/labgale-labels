POINTS_PER_MM = 72.0 / 25.4


def mm_to_pt(value: float) -> float:
    return value * POINTS_PER_MM


def pt_to_mm(value: float) -> float:
    return value / POINTS_PER_MM
