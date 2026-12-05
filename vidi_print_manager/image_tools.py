from pathlib import Path
import cv2
import numpy as np


def order_points(points):
    """Return four points ordered as top-left, top-right, bottom-right, bottom-left."""
    pts = np.asarray(points, dtype="float32").reshape(4, 2)
    rect = np.zeros((4, 2), dtype="float32")
    sums = pts.sum(axis=1)
    diffs = np.diff(pts, axis=1).reshape(-1)
    rect[0], rect[2] = pts[np.argmin(sums)], pts[np.argmax(sums)]
    rect[1], rect[3] = pts[np.argmin(diffs)], pts[np.argmax(diffs)]
    return rect


def _quad_candidates(image):
    """Find quadrilateral candidates using several edge maps and threshold passes."""
    h, w = image.shape[:2]
    scale = min(1.0, 1800.0 / max(h, w))
    work = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else image.copy()
    gray = cv2.cvtColor(work, cv2.COLOR_BGR2GRAY)
    gray = cv2.bilateralFilter(gray, 9, 55, 55)

    masks = []
    # Multiple edge thresholds help with both light and dark card borders.
    for low, high in ((20, 75), (35, 120), (55, 170)):
        masks.append(cv2.Canny(gray, low, high))
    # Adaptive threshold helps when the background lighting is uneven.
    adaptive = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY, 41, 9
    )
    masks.extend((adaptive, cv2.bitwise_not(adaptive)))

    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    candidates = []
    seen = set()
    scaled_area = work.shape[0] * work.shape[1]

    for mask in masks:
        closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)
        closed = cv2.dilate(closed, kernel, iterations=1)
        contours, _ = cv2.findContours(closed, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:160]:
            area = cv2.contourArea(contour)
            if area < scaled_area * 0.006 or area > scaled_area * 0.97:
                continue
            perimeter = cv2.arcLength(contour, True)
            for epsilon in (0.010, 0.015, 0.022, 0.030, 0.040):
                polygon = cv2.approxPolyDP(contour, epsilon * perimeter, True)
                if len(polygon) != 4 or not cv2.isContourConvex(polygon):
                    continue
                pts = order_points(polygon.reshape(4, 2) / scale)
                tl, tr, br, bl = pts
                width = max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl))
                height = max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr))
                if min(width, height) < 35:
                    continue
                ratio = max(width, height) / max(1.0, min(width, height))
                original_area = area / (scale * scale)
                # Deduplicate nearly identical quadrilaterals found by multiple masks.
                key = tuple(np.round(pts.reshape(-1) / 12).astype(int).tolist())
                if key in seen:
                    break
                seen.add(key)
                candidates.append((pts, original_area, ratio, width, height))
                break

    return candidates


def detect_card_corners(source: str):
    """Detect card corners. Return None when evidence is weak rather than guessing."""
    image = cv2.imread(str(source))
    if image is None:
        return None, "Image could not be opened."
    h, w = image.shape[:2]
    candidates = _quad_candidates(image)
    card_candidates = [
        c for c in candidates
        if 1.25 <= c[2] <= 2.05 and (h * w * 0.012) <= c[1] <= (h * w * 0.92)
    ]
    if not card_candidates:
        return None, "Automatic detection was not confident. Drag the four crop handles to the card edges."
    best = max(
        card_candidates,
        key=lambda c: (c[1] / (h * w)) * np.exp(-abs(c[2] - 1.586) * 1.5)
    )
    return best[0], "Four card corners detected. Check the crop handles before applying."


def _warp(image, points, card=False):
    pts = order_points(points)
    tl, tr, br, bl = pts
    width = int(max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl)))
    height = int(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl)))
    if width < 60 or height < 40:
        raise ValueError("Selected crop is too small. Move the handles onto the four card corners.")

    # Normalize ID cards to landscape, including images photographed in portrait.
    if card and height > width:
        pts = np.array([bl, tl, tr, br], dtype="float32")
        width, height = height, width

    target = np.array(
        [[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]],
        dtype="float32"
    )
    transform = cv2.getPerspectiveTransform(pts, target)
    return cv2.warpPerspective(
        image, transform, (width, height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE
    )


def crop_from_points(source: str, destination: str, points, card=True):
    """Perspective-correct an image from explicit four-corner coordinates."""
    image = cv2.imread(str(source))
    if image is None:
        return False, "Unsupported or unreadable image."
    try:
        pts = np.asarray(points, dtype="float32").reshape(4, 2)
        h, w = image.shape[:2]
        if np.any(pts[:, 0] < 0) or np.any(pts[:, 0] > w) or np.any(pts[:, 1] < 0) or np.any(pts[:, 1] > h):
            return False, "Crop handles must stay inside the image."
        corrected = _warp(image, pts, card=card)
    except Exception as exc:
        return False, f"Could not apply the four-corner crop: {exc}"
    out = Path(destination)
    out.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(out), corrected, [cv2.IMWRITE_JPEG_QUALITY, 96]):
        return False, "Could not save corrected image."
    return True, "All four selected corners were perspective-corrected. Inspect before printing."


def auto_correct(source: str, destination: str, mode="document"):
    image = cv2.imread(str(source))
    if image is None:
        return False, "Unsupported or unreadable image."
    candidates = _quad_candidates(image)
    h, w = image.shape[:2]
    chosen = None

    if mode in ("card", "auto"):
        card_candidates = [
            c for c in candidates
            if 1.25 <= c[2] <= 2.05
            and (h * w * 0.012) <= c[1] <= (h * w * 0.92)
        ]
        if card_candidates:
            chosen = max(
                card_candidates,
                key=lambda c: (c[1] / (h * w)) * np.exp(-abs(c[2] - 1.586) * 1.5)
            )
        elif mode == "card":
            return False, "Card edges not clear enough for safe automatic cropping. Use the four-corner adjustment tool."

    if chosen is None:
        page_candidates = [c for c in candidates if c[1] > h * w * 0.10]
        if page_candidates:
            chosen = max(page_candidates, key=lambda c: c[1])
        elif candidates and mode != "auto":
            chosen = max(candidates, key=lambda c: c[1])
        else:
            return False, "No reliable boundary detected. Original image was preserved."

    try:
        corrected = _warp(image, chosen[0], card=(mode == "card"))
    except Exception as exc:
        return False, f"Could not straighten detected boundary: {exc}"

    out = Path(destination)
    out.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(out), corrected, [cv2.IMWRITE_JPEG_QUALITY, 96]):
        return False, "Could not save corrected image."
    label = "ID card" if mode in ("card", "auto") and 1.25 <= chosen[2] <= 2.05 else "Document"
    return True, f"{label} detected and perspective-straightened. Inspect before printing."


def enhance_image(source: str, destination: str, brightness=0, sharpness=0, automatic=False):
    image = cv2.imread(str(source))
    if image is None:
        return False, "Unsupported or unreadable image."
    result = image.copy()
    if automatic:
        lab = cv2.cvtColor(result, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        result = cv2.cvtColor(cv2.merge((clahe.apply(l), a, b)), cv2.COLOR_LAB2BGR)
        result = cv2.fastNlMeansDenoisingColored(result, None, 3, 3, 7, 21)
    if brightness:
        result = cv2.convertScaleAbs(result, alpha=1.0, beta=int(brightness))
    if sharpness:
        amount = max(0.0, min(2.0, float(sharpness) / 50.0))
        blurred = cv2.GaussianBlur(result, (0, 0), 2.0)
        result = cv2.addWeighted(result, 1.0 + amount, blurred, -amount, 0)
    out = Path(destination)
    out.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(out), result, [cv2.IMWRITE_JPEG_QUALITY, 96]):
        return False, "Could not save enhanced image."
    return True, "Image enhancement applied. Original file remains unchanged."
