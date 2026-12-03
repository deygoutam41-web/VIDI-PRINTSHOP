from pathlib import Path
import cv2
import numpy as np

def order_points(points):
    rect = np.zeros((4, 2), dtype="float32")
    sums = points.sum(axis=1)
    diffs = np.diff(points, axis=1).reshape(-1)
    rect[0], rect[2] = points[np.argmin(sums)], points[np.argmax(sums)]
    rect[1], rect[3] = points[np.argmin(diffs)], points[np.argmax(diffs)]
    return rect

def auto_correct(source: str, destination: str):
    image = cv2.imread(source)
    if image is None:
        return False, "Unsupported or unreadable image."
    h, w = image.shape[:2]
    scale = min(1.0, 1400.0 / max(h, w))
    work = cv2.resize(image, None, fx=scale, fy=scale) if scale < 1 else image.copy()
    gray = cv2.cvtColor(work, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(gray, 45, 140)
    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    page = None
    for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:30]:
        perimeter = cv2.arcLength(contour, True)
        polygon = cv2.approxPolyDP(contour, 0.02 * perimeter, True)
        if len(polygon) == 4 and cv2.contourArea(polygon) > work.shape[0] * work.shape[1] * 0.10:
            page = polygon.reshape(4, 2).astype("float32") / scale
            break
    if page is None:
        # Avoid destructive guessed cropping. Preserve full frame when a page boundary is uncertain.
        Path(destination).parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(destination, image)
        return False, "No reliable page boundary detected. Original framing was preserved; use manual crop."
    tl, tr, br, bl = order_points(page)
    width = int(max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl)))
    height = int(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl)))
    if width < 80 or height < 80:
        return False, "Detected page boundary was too small."
    target = np.array([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]], dtype="float32")
    transform = cv2.getPerspectiveTransform(order_points(page), target)
    corrected = cv2.warpPerspective(image, transform, (width, height))
    Path(destination).parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(destination, corrected):
        return False, "Could not save corrected image."
    return True, "Document cropped and perspective-corrected. Inspect before printing."
