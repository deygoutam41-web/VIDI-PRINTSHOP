import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from vidi_print_manager.image_tools import ID1_ASPECT, auto_correct, detect_card_corners


class AutomaticIdCardCropTests(unittest.TestCase):
    def _make_card_photo(self, background, card, border, corners=None):
        canvas = np.full((900, 1200, 3), background, dtype=np.uint8)
        if corners is None:
            corners = np.array(
                [[250, 200], [950, 245], [900, 680], [200, 625]],
                dtype=np.int32,
            )
        else:
            corners = np.asarray(corners, dtype=np.int32)
        cv2.fillConvexPoly(canvas, corners, card)
        cv2.polylines(canvas, [corners], True, border, thickness=8, lineType=cv2.LINE_AA)
        # Print realistic text lines inside the card; these must not become the crop.
        for y in (350, 400, 450, 500):
            cv2.line(canvas, (330, y), (760, y + 15), (90, 90, 90), 5, cv2.LINE_AA)
        return canvas

    def _assert_auto_crop(self, photo):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "id-photo.png"
            output = Path(folder) / "id-cropped.jpg"
            self.assertTrue(cv2.imwrite(str(source), photo))
            corners, message = detect_card_corners(str(source))
            self.assertIsNotNone(corners, message)
            ok, message = auto_correct(str(source), str(output), mode="card")
            self.assertTrue(ok, message)
            self.assertTrue(output.exists())
            cropped = cv2.imread(str(output))
            self.assertIsNotNone(cropped)
            height, width = cropped.shape[:2]
            self.assertGreater(width, 200)
            self.assertGreater(height, 100)
            self.assertAlmostEqual(width / height, ID1_ASPECT, delta=0.015)

    def test_high_contrast_card(self):
        self._assert_auto_crop(self._make_card_photo(75, (245, 245, 240), (15, 15, 15)))

    def test_low_contrast_card(self):
        self._assert_auto_crop(self._make_card_photo(232, (248, 248, 244), (175, 175, 170)))

    def test_rotated_card(self):
        centre = np.array([600.0, 450.0])
        width, height = 720.0, 420.0
        angle = np.deg2rad(35.0)
        axis_w = np.array([np.cos(angle), np.sin(angle)]) * (width / 2)
        axis_h = np.array([-np.sin(angle), np.cos(angle)]) * (height / 2)
        corners = np.array([
            centre - axis_w - axis_h,
            centre + axis_w - axis_h,
            centre + axis_w + axis_h,
            centre - axis_w + axis_h,
        ])
        self._assert_auto_crop(
            self._make_card_photo(75, (245, 245, 240), (15, 15, 15), corners)
        )

    def test_perspective_skewed_card(self):
        corners = np.array(
            [[270, 230], [925, 305], [865, 650], [215, 575]],
            dtype=np.int32,
        )
        self._assert_auto_crop(
            self._make_card_photo(85, (235, 240, 232), (25, 25, 25), corners)
        )


if __name__ == "__main__":
    unittest.main()
