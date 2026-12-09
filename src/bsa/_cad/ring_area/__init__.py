"""Projected ring area adapted from ezdxf.math.construct2d.area / np_area (MIT)."""
import math


def projected_area(points):
    if len(points) < 3:
        return 0.0
    # Translate before summing to preserve small floor areas at survey coordinates.
    x0, y0 = points[0][:2]
    pairs = zip(points, (*points[1:], points[0]))
    return abs(math.fsum((a[0]-x0)*(b[1]-y0) - (a[1]-y0)*(b[0]-x0) for a, b in pairs)) / 2
