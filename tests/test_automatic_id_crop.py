import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from vidi_print_manager.image_tools import ID1_ASPECT, auto_correct, detect_card_corners


class AutomaticIdCardCropTests(unittest.TestCase):
    def _make_card_photo(self, background, card, border):
        canvas = np.full((900, 1200, 3), background, dtype=np.uint8)
        corners = np.array(
            [[250, 200], [950, 245], [900, 680], [200, 625]],
            dtype=np.int32,
        )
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


if __name__ == "__main__":
    unittest.main()
