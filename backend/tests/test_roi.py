import numpy as np

from app.vision.motion import MotionDetector, in_roi

SHAPE = (1000, 2000)          # h, w
ROI = [(0.25, 0.4), (0.75, 0.4), (0.75, 1.0), (0.25, 1.0)]  # x: 500..1500, y: 400..1000
# Çapraz kamera: sağ alttaki ataç yeri dışarıda bırakılmış beşgen
POLY = [(0.1, 0.3), (0.6, 0.3), (0.9, 0.6), (0.6, 1.0), (0.1, 1.0)]


def test_plate_inside_roi_kept():
    assert in_roi((900, 700, 1100, 760), SHAPE, ROI)


def test_parked_plate_outside_roi_dropped():
    assert not in_roi((100, 100, 300, 160), SHAPE, ROI)


def test_read_without_box_kept():
    assert in_roi(None, SHAPE, ROI)


def test_polygon_cut_corner_dropped():
    # (1700, 900) dikdörtgen sınır kutusunda ama kesilen köşede
    assert not in_roi((1650, 880, 1750, 920), SHAPE, POLY)
    assert in_roi((900, 700, 1100, 760), SHAPE, POLY)


def test_motion_outside_polygon_ignored():
    m = MotionDetector(POLY, threshold=0.01)
    frame = np.zeros((*SHAPE, 3), np.uint8)
    assert not m.update(frame)
    outside = frame.copy()
    outside[800:1000, 1600:1800] = 255     # kesilen köşede hareket (ataç yeri)
    assert not m.update(outside)
    inside = frame.copy()
    inside[600:800, 600:900] = 255
    assert m.update(inside)
