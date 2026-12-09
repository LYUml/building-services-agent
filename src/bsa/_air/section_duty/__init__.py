"""SI duct section quantities from Jeremy Simonneau, used by the floor schedule."""
import math


def velocity(flow_m3s: float, area_m2: float) -> float:
    """
    Calculate mean air velocity.

    Parameters
    ----------
    flow_m3s : float
        Volumetric airflow in m³/s.
    area_m2 : float
        Cross-sectional area in m².

    Returns
    -------
    float
        Mean velocity in m/s.
    """
    if area_m2 <= 0:
        raise ValueError("Cross-sectional area must be positive.")
    return flow_m3s / area_m2


def round_area(diameter_m: float) -> float:
    """Cross-sectional area of a round duct in m²."""
    return math.pi * (diameter_m / 2) ** 2


def rectangular_area(width_m: float, height_m: float) -> float:
    """Cross-sectional area of a rectangular duct in m²."""
    return width_m * height_m


def rectangular_hydraulic_diameter(width_m: float, height_m: float) -> float:
    """
    Hydraulic diameter of a rectangular duct.

    Dh = 4A / P = 2WH / (W + H)

    Parameters
    ----------
    width_m : float
        Duct width in metres.
    height_m : float
        Duct height in metres.

    Returns
    -------
    float
        Hydraulic diameter in metres.
    """
    return (2 * width_m * height_m) / (width_m + height_m)
