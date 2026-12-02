from app.vision.motion import in_roi

SHAPE = (1000, 2000)          # h, w
ROI = (0.25, 0.4, 0.75, 1.0)  # x: 500..1500, y: 400..1000


def test_plate_inside_roi_kept():
    assert in_roi((900, 700, 1100, 760), SHAPE, ROI)


def test_parked_plate_outside_roi_dropped():
    assert not in_roi((100, 100, 300, 160), SHAPE, ROI)


def test_read_without_box_kept():
    assert in_roi(None, SHAPE, ROI)
