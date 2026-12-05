from pathlib import Path

import cv2
import numpy as np

ID1_ASPECT = 85.60 / 53.98


def order_points(points):
    """Order four convex corners cyclically, including cards rotated in the photo.

    Sorting by angle around the centre avoids the crossed-corner failures that
    the usual min/max(sum/difference) shortcut can produce on rotated cards.
    The order is clockwise in image coordinates and starts at the top-left-most
    corner for a stable preview.
    """
    pts = np.asarray(points, dtype="float32").reshape(4, 2)
    if not np.isfinite(pts).all():
        raise ValueError("Card corners contain invalid coordinates.")
    centre = pts.mean(axis=0)
    angles = np.arctan2(pts[:, 1] - centre[1], pts[:, 0] - centre[0])
    ordered = pts[np.argsort(angles)]
    signed_area = cv2.contourArea(ordered.reshape(-1, 1, 2), oriented=True)
    if signed_area < 0:
        ordered = ordered[[0, 3, 2, 1]]
    start = int(np.argmin(ordered[:, 0] + ordered[:, 1]))
    return np.roll(ordered, -start, axis=0).astype("float32")


def _candidate_metrics(points):
    pts = order_points(points)
    tl, tr, br, bl = pts
    top = float(np.linalg.norm(tr - tl))
    bottom = float(np.linalg.norm(br - bl))
    right = float(np.linalg.norm(br - tr))
    left = float(np.linalg.norm(bl - tl))
    mean_width = (top + bottom) / 2.0
    mean_height = (left + right) / 2.0
    ratio = max(mean_width, mean_height) / max(1.0, min(mean_width, mean_height))
    area = abs(float(cv2.contourArea(pts.reshape(-1, 1, 2))))
    opposite_side_balance = (
        min(top, bottom) / max(1.0, max(top, bottom))
    ) * (
        min(left, right) / max(1.0, max(left, right))
    )
    angles = []
    for index in range(4):
        previous = pts[(index - 1) % 4] - pts[index]
        following = pts[(index + 1) % 4] - pts[index]
        denominator = max(1.0, float(np.linalg.norm(previous) * np.linalg.norm(following)))
        cosine = float(np.clip(np.dot(previous, following) / denominator, -1.0, 1.0))
        angles.append(float(np.degrees(np.arccos(cosine))))
    angle_ok = all(25.0 <= angle <= 155.0 for angle in angles)
    return pts, area, ratio, mean_width, mean_height, opposite_side_balance, angle_ok


def _edge_masks(gray):
    """Create complementary masks to handle light/dark cards and uneven lighting."""
    masks = []
    denoised = cv2.bilateralFilter(gray, 9, 55, 55)
    clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
    enhanced = clahe.apply(denoised)

    for source in (denoised, enhanced):
        for low, high in ((18, 65), (28, 95), (40, 135), (60, 180)):
            masks.append(cv2.Canny(source, low, high, L2gradient=True))

    adaptive = cv2.adaptiveThreshold(
        enhanced, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY, 41, 7
    )
    masks.extend((adaptive, cv2.bitwise_not(adaptive)))

    # Morphological gradient recovers weak card boundaries without depending
    # on one Canny threshold.
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    gradient = cv2.morphologyEx(enhanced, cv2.MORPH_GRADIENT, kernel)
    _, gradient_binary = cv2.threshold(
        gradient, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )
    masks.append(gradient_binary)
    return masks


def _quad_candidates(image):
    """Detect four-corner card candidates across several edge/threshold passes."""
    h, w = image.shape[:2]
    scale = min(1.0, 1800.0 / max(h, w))
    work = (
        cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        if scale < 1 else image.copy()
    )
    gray = cv2.cvtColor(work, cv2.COLOR_BGR2GRAY)
    image_area = float(work.shape[0] * work.shape[1])
    close_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7))
    candidates = []
    seen = set()

    for mask in _edge_masks(gray):
        closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, close_kernel, iterations=2)
        closed = cv2.dilate(closed, None, iterations=1)
        contours, _ = cv2.findContours(
            closed, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE
        )

        for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:180]:
            contour_area = float(cv2.contourArea(contour))
            if contour_area < image_area * 0.003 or contour_area > image_area * 0.985:
                continue

            perimeter = cv2.arcLength(contour, True)
            # A range of epsilon values covers sharp and rounded card corners.
            for epsilon in (0.008, 0.012, 0.018, 0.025, 0.035, 0.050, 0.070):
                polygon = cv2.approxPolyDP(contour, epsilon * perimeter, True)
                if len(polygon) != 4 or not cv2.isContourConvex(polygon):
                    continue

                points = order_points(polygon.reshape(4, 2) / scale)
                points, area, ratio, mean_width, mean_height, side_balance, angle_ok = _candidate_metrics(points)
                original_area = area
                if min(mean_width, mean_height) < 40:
                    continue
                area_fraction = original_area / float(h * w)
                if area_fraction < 0.004 or area_fraction > 0.97:
                    continue
                if not (1.28 <= ratio <= 2.05) or not angle_ok or side_balance < 0.30:
                    continue

                # Ignore any quadrilateral whose corners all sit on the photo
                # boundary; those are often the image itself, not the card.
                border_margin_x = max(3.0, w * 0.004)
                border_margin_y = max(3.0, h * 0.004)
                at_left = np.all(points[:, 0] <= border_margin_x)
                at_right = np.all(points[:, 0] >= w - border_margin_x)
                at_top = np.all(points[:, 1] <= border_margin_y)
                at_bottom = np.all(points[:, 1] >= h - border_margin_y)
                if (at_left or at_right) and (at_top or at_bottom):
                    continue

                key = tuple(np.round(points.reshape(-1) / 8).astype(int).tolist())
                if key in seen:
                    break
                seen.add(key)
                candidates.append({
                    "points": points,
                    "area": original_area,
                    "area_fraction": area_fraction,
                    "ratio": ratio,
                    "width": mean_width,
                    "height": mean_height,
                    "side_balance": side_balance,
                })
                break

    return candidates


def _choose_card_candidate(image, candidates):
    if not candidates:
        return None, 0.0

    h, w = image.shape[:2]
    scored = []
    for candidate in candidates:
        ratio_error = abs(np.log(candidate["ratio"] / ID1_ASPECT))
        ratio_score = float(np.exp(-5.2 * ratio_error))
        area_fraction = candidate["area_fraction"]

        # Cap area contribution so a large background rectangle cannot win
        # merely because it occupies more of the photograph than the card.
        area_score = float(np.sqrt(max(0.0, min(area_fraction, 0.45))))
        edge_margin = min(
            candidate["points"][:, 0].min() / max(1.0, w),
            candidate["points"][:, 1].min() / max(1.0, h),
            (w - candidate["points"][:, 0].max()) / max(1.0, w),
            (h - candidate["points"][:, 1].max()) / max(1.0, h),
        )
        margin_score = 0.82 + 0.18 * min(1.0, max(0.0, edge_margin) * 5.0)
        geometry_score = 0.72 + 0.28 * candidate["side_balance"]
        score = ratio_score * area_score * margin_score * geometry_score
        scored.append((score, candidate))

    scored.sort(key=lambda item: item[0], reverse=True)
    best_score, best = scored[0]

    # Prefer a more card-shaped nested contour when the largest candidate is
    # likely to be the paper/table edge surrounding the actual ID.
    for score, candidate in scored[1:]:
        if candidate["area_fraction"] < best["area_fraction"] * 0.72:
            if candidate["ratio"] and abs(np.log(candidate["ratio"] / ID1_ASPECT)) < 0.055:
                if score >= best_score * 0.82:
                    best_score, best = score, candidate
                    break

    return best, float(best_score)


def detect_card_corners(source: str):
    """Return the automatically detected four corners and a confidence message."""
    image = cv2.imread(str(source))
    if image is None:
        return None, "Image could not be opened."
    candidates = _quad_candidates(image)
    best, confidence = _choose_card_candidate(image, candidates)
    if best is None or confidence < 0.14:
        return None, "Card edges could not be identified reliably. Original image was preserved."
    return best["points"], "Four ID-card corners detected automatically."


def _warp(image, points, card=False):
    points, _, _, mean_width, mean_height, _, angle_ok = _candidate_metrics(points)
    if min(mean_width, mean_height) < 40:
        raise ValueError("The detected crop is too small.")
    if not angle_ok:
        raise ValueError("The detected corners do not form a safe rectangular crop.")

    if card:
        # If the card is photographed in portrait orientation, rotate the
        # cyclic corner sequence so the longer card edges become the output width.
        if mean_height > mean_width:
            points = points[[3, 0, 1, 2]]
            mean_width, mean_height = mean_height, mean_width

        # ID-1 physical aspect is 85.60 x 53.98 mm. Use the observed average
        # edge lengths while enforcing that ratio for reliable actual-size output.
        out_width = int(max(mean_width, mean_height * ID1_ASPECT))
        out_height = int(round(out_width / ID1_ASPECT))
    else:
        out_width = int(max(mean_width, 1))
        out_height = int(max(mean_height, 1))

    if out_width < 60 or out_height < 40:
        raise ValueError("The detected crop is too small.")

    target = np.array(
        [[0, 0], [out_width - 1, 0],
         [out_width - 1, out_height - 1], [0, out_height - 1]],
        dtype="float32"
    )
    transform = cv2.getPerspectiveTransform(points.astype("float32"), target)
    return cv2.warpPerspective(
        image, transform, (out_width, out_height),
        flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
    )


def auto_correct(source: str, destination: str, mode="document"):
    image = cv2.imread(str(source))
    if image is None:
        return False, "Unsupported or unreadable image."

    candidates = _quad_candidates(image)
    h, w = image.shape[:2]

    if mode in ("card", "auto"):
        chosen, confidence = _choose_card_candidate(image, candidates)
        if chosen is None or confidence < 0.14:
            return False, (
                "ID-card corners were not clear enough for a safe automatic crop. "
                "The original photo was preserved. Take a straight, glare-free photo "
                "with the complete card visible against a contrasting background."
            )
    else:
        page_candidates = [
            item for item in candidates
            if item["area_fraction"] >= 0.10
        ]
        if page_candidates:
            chosen = max(page_candidates, key=lambda item: item["area"])
        else:
            return False, "No reliable document boundary detected. Original image was preserved."

    try:
        corrected = _warp(image, chosen["points"], card=(mode in ("card", "auto")))
    except Exception as exc:
        return False, f"Could not straighten detected boundary: {exc}"

    out = Path(destination)
    out.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(out), corrected, [cv2.IMWRITE_JPEG_QUALITY, 97]):
        return False, "Could not save corrected image."

    label = "ID card" if mode in ("card", "auto") else "Document"
    return True, f"{label} automatically cropped corner-to-corner and straightened. Inspect before printing."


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
    if not cv2.imwrite(str(out), result, [cv2.IMWRITE_JPEG_QUALITY, 97]):
        return False, "Could not save enhanced image."
    return True, "Image enhancement applied. Original file remains unchanged."
