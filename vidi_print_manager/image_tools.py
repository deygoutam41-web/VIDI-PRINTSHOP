from pathlib import Path
import cv2
import numpy as np

def order_points(points):
    pts = np.asarray(points, dtype="float32").reshape(4, 2)
    rect = np.zeros((4, 2), dtype="float32")
    sums = pts.sum(axis=1)
    diffs = np.diff(pts, axis=1).reshape(-1)
    rect[0], rect[2] = pts[np.argmin(sums)], pts[np.argmax(sums)]
    rect[1], rect[3] = pts[np.argmin(diffs)], pts[np.argmax(diffs)]
    return rect

def _quad_candidates(image):
    h, w = image.shape[:2]
    scale = min(1.0, 1600.0 / max(h, w))
    work = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else image.copy()
    gray = cv2.cvtColor(work, cv2.COLOR_BGR2GRAY)
    gray = cv2.bilateralFilter(gray, 9, 60, 60)
    edges = cv2.Canny(gray, 35, 120)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    edges = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel, iterations=2)
    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    candidates = []
    image_area = h * w
    for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:100]:
        area = cv2.contourArea(contour)
        if area < image_area * 0.008:
            continue
        perimeter = cv2.arcLength(contour, True)
        for epsilon in (0.018, 0.025, 0.035, 0.045):
            polygon = cv2.approxPolyDP(contour, epsilon * perimeter, True)
            if len(polygon) != 4 or not cv2.isContourConvex(polygon):
                continue
            pts = order_points(polygon.reshape(4, 2) / scale)
            tl, tr, br, bl = pts
            width = max(np.linalg.norm(tr-tl), np.linalg.norm(br-bl))
            height = max(np.linalg.norm(bl-tl), np.linalg.norm(br-tr))
            if min(width, height) < 45:
                continue
            ratio = max(width, height) / max(1.0, min(width, height))
            candidates.append((pts, area/(scale*scale), ratio, width, height))
            break
    return candidates

def detect_card_corners(source: str):
    image = cv2.imread(str(source))
    if image is None:
        return None, "Image could not be opened."
    candidates = _quad_candidates(image)
    # Standard ID-1 cards are approximately 1.586:1. Accept either orientation.
    card_candidates = [c for c in candidates if 1.30 <= c[2] <= 1.95]
    if not card_candidates:
        return None, "No reliable card outline found. Move the card onto a plain, contrasting surface and try again."
    h, w = image.shape[:2]
    # Prefer a large, card-shaped quadrilateral, not the outside edge of the photo.
    best = max(card_candidates, key=lambda c: (c[1] / (h*w)) * np.exp(-abs(c[2]-1.586)*1.8))
    return best[0], "Card boundary detected."

def _warp(image, points, card=False):
    tl, tr, br, bl = order_points(points)
    width = int(max(np.linalg.norm(br-bl), np.linalg.norm(tr-tl)))
    height = int(max(np.linalg.norm(tr-br), np.linalg.norm(tl-bl)))
    if width < 60 or height < 40:
        raise ValueError("Detected boundary is too small.")
    # Normalize ID card output to landscape orientation.
    if card and height > width:
        width, height = height, width
        points = np.array([order_points(points)[3], order_points(points)[0],
                           order_points(points)[1], order_points(points)[2]], dtype="float32")
    target = np.array([[0,0],[width-1,0],[width-1,height-1],[0,height-1]], dtype="float32")
    transform = cv2.getPerspectiveTransform(order_points(points), target)
    return cv2.warpPerspective(image, transform, (width,height), flags=cv2.INTER_CUBIC)

def auto_correct(source: str, destination: str, mode="document"):
    image = cv2.imread(str(source))
    if image is None:
        return False, "Unsupported or unreadable image."
    candidates = _quad_candidates(image)
    h, w = image.shape[:2]
    chosen = None
    if mode in ("card", "auto"):
        # ID-1 card aspect ratio is about 1.586:1. For automatic mode,
        # accept a card only when it occupies a meaningful part of the photo.
        card_candidates = [c for c in candidates
                           if 1.30 <= c[2] <= 1.95
                           and (h*w*0.035) <= c[1] <= (h*w*0.82)]
        if card_candidates:
            chosen = max(card_candidates,
                         key=lambda c: (c[1]/(h*w)) * np.exp(-abs(c[2]-1.586)*1.8))
        elif mode == "card":
            return False, "ID card boundary not detected. Place the complete card on a plain contrasting background, avoid glare, and try again."
    if chosen is None:
        page_candidates = [c for c in candidates if c[1] > h*w*0.10]
        if page_candidates:
            # Prefer page-like proportions while favouring the largest clear outline.
            def page_score(c):
                ratio = c[2]
                page_shape = 1.0 if (1.20 <= ratio <= 1.55 or 1.55 < ratio <= 1.95) else 0.75
                return c[1] * page_shape
            chosen = max(page_candidates, key=page_score)
        elif candidates and mode != "auto":
            chosen = max(candidates, key=lambda c:c[1])
        else:
            return False, "No reliable card or document boundary detected. Original image was preserved."
    try:
        corrected = _warp(image, chosen[0], card=(mode == "card"))
    except Exception as exc:
        return False, f"Could not straighten detected boundary: {exc}"
    out = Path(destination)
    out.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(out), corrected):
        return False, "Could not save corrected image."
    label = "ID card" if mode in ("card", "auto") and 1.30 <= chosen[2] <= 1.95 else "Document"
    return True, f"{label} detected, cropped and perspective-straightened. Inspect before printing."

def enhance_image(source: str, destination: str, brightness=0, sharpness=0, automatic=False):
    image = cv2.imread(str(source))
    if image is None:
        return False, "Unsupported or unreadable image."
    result = image.copy()
    if automatic:
        lab = cv2.cvtColor(result, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8,8))
        result = cv2.cvtColor(cv2.merge((clahe.apply(l),a,b)), cv2.COLOR_LAB2BGR)
        result = cv2.fastNlMeansDenoisingColored(result, None, 3, 3, 7, 21)
    if brightness:
        result = cv2.convertScaleAbs(result, alpha=1.0, beta=int(brightness))
    if sharpness:
        amount = max(0.0, min(2.0, float(sharpness)/50.0))
        blurred = cv2.GaussianBlur(result, (0,0), 2.0)
        result = cv2.addWeighted(result, 1.0+amount, blurred, -amount, 0)
    out = Path(destination)
    out.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(out), result):
        return False, "Could not save enhanced image."
    return True, "Image enhancement applied. Original file remains unchanged."
