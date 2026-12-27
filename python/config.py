from dataclasses import dataclass

@dataclass(frozen=True)
class VarioConfig:
    # Kalibrasi disesuaikan untuk tanaman padi dan pompa Taffware 12V 70 PSI
    min_canopy_height_cm: float = 7.0
    medium_canopy_height_cm: float = 25.0
    tall_canopy_height_cm: float = 55.0
    sparse_coverage_pct: float = 20.0
    medium_coverage_pct: float = 50.0
    dense_coverage_pct: float = 70.0
    height_score_weight: float = 0.45
    coverage_score_weight: float = 0.55
    pwm_none: int = 0
    pwm_sparse: int = 65
    pwm_medium: int = 85
    pwm_dense: int = 110

CONFIG = VarioConfig()
