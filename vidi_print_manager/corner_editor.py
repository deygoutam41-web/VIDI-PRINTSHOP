from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QBrush, QColor, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QGraphicsEllipseItem, QGraphicsItem,
    QGraphicsPixmapItem, QGraphicsPolygonItem, QGraphicsScene,
    QGraphicsView, QLabel, QVBoxLayout, QHBoxLayout, QPushButton
)


class _CornerHandle(QGraphicsEllipseItem):
    def __init__(self, index: int, radius: float, editor: "CornerCropDialog"):
        super().__init__(-radius, -radius, radius * 2, radius * 2)
        self.index = index
        self.radius = radius
        self.editor = editor
        self.setBrush(QBrush(QColor("#1687f8")))
        self.setPen(QPen(QColor("#ffffff"), 3))
        self.setZValue(10)
        self.setFlags(
            QGraphicsItem.ItemIsMovable
            | QGraphicsItem.ItemSendsGeometryChanges
            | QGraphicsItem.ItemIgnoresTransformations
        )
        self.setCursor(Qt.OpenHandCursor)
        self.setToolTip(("Top-left", "Top-right", "Bottom-right", "Bottom-left")[index] + " card corner")

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionChange and self.scene():
            rect = self.scene().sceneRect()
            x = min(max(float(value.x()), 0.0), max(0.0, rect.width()))
            y = min(max(float(value.y()), 0.0), max(0.0, rect.height()))
            return QPointF(x, y)
        result = super().itemChange(change, value)
        if change == QGraphicsItem.ItemPositionHasChanged:
            self.editor.refresh_polygon()
        return result


class CornerCropDialog(QDialog):
    """Interactive four-corner perspective crop editor for ID card images."""

    def __init__(self, image_path: str | Path, detected_points=None, parent=None):
        super().__init__(parent)
        self.image_path = Path(image_path)
        self.original_pixmap = QPixmap(str(self.image_path))
        if self.original_pixmap.isNull():
            raise ValueError(f"Cannot load image for crop: {self.image_path}")

        self.setWindowTitle("ID Card — Confirm all four corners")
        self.resize(1000, 760)
        self.setMinimumSize(720, 560)

        original_size = self.original_pixmap.size()
        self.original_width = float(original_size.width())
        self.original_height = float(original_size.height())
        if self.original_width <= 0 or self.original_height <= 0:
            raise ValueError("The selected image has invalid dimensions.")

        max_width, max_height = 900, 590
        self.display_pixmap = self.original_pixmap.scaled(
            max_width, max_height, Qt.KeepAspectRatio, Qt.SmoothTransformation
        )
        self.scale_x = self.original_width / self.display_pixmap.width()
        self.scale_y = self.original_height / self.display_pixmap.height()

        root = QVBoxLayout(self)
        title = QLabel("Move each blue handle to the exact outside edge of the ID card.")
        title.setStyleSheet("font-size:16px;font-weight:700")
        root.addWidget(title)

        if detected_points is None:
            self.detect_status = QLabel(
                "Automatic detection was not confident. The handles are placed near the photo edges; "
                "drag all four handles onto the card corners before confirming."
            )
        else:
            self.detect_status = QLabel(
                "Four corners were detected automatically. Check that each handle touches the card edge; "
                "drag any handle that is not exact."
            )
        self.detect_status.setWordWrap(True)
        self.detect_status.setStyleSheet(
            "background:#eef5ff;color:#294d7c;padding:9px;border-radius:6px"
        )
        root.addWidget(self.detect_status)

        self.scene = QGraphicsScene(self)
        self.scene.setSceneRect(
            QRectF(0, 0, self.display_pixmap.width(), self.display_pixmap.height())
        )
        self.image_item = QGraphicsPixmapItem(self.display_pixmap)
        self.image_item.setZValue(0)
        self.scene.addItem(self.image_item)

        self.polygon_item = QGraphicsPolygonItem()
        self.polygon_item.setPen(QPen(QColor("#ff9f1c"), 3, Qt.DashLine))
        self.polygon_item.setBrush(QBrush(QColor(255, 159, 28, 35)))
        self.polygon_item.setZValue(5)
        self.scene.addItem(self.polygon_item)

        self.view = QGraphicsView(self.scene)
        self.view.setRenderHints(self.view.renderHints())
        self.view.setAlignment(Qt.AlignCenter)
        self.view.setDragMode(QGraphicsView.NoDrag)
        self.view.setBackgroundBrush(QBrush(QColor("#e4eaf2")))
        self.view.setMinimumHeight(380)
        root.addWidget(self.view, 1)

        self.radius = 10.0
        if detected_points is not None:
            pts = [
                (float(p[0]) / self.scale_x, float(p[1]) / self.scale_y)
                for p in detected_points
            ]
            if len(pts) != 4:
                pts = self._default_points()
        else:
            pts = self._default_points()

        self.handles = []
        for index, (x, y) in enumerate(pts):
            handle = _CornerHandle(index, self.radius, self)
            handle.setPos(x, y)
            self.scene.addItem(handle)
            self.handles.append(handle)
        self.refresh_polygon()

        action_row = QHBoxLayout()
        reset = QPushButton("Reset corner handles")
        reset.clicked.connect(self.reset_points)
        action_row.addWidget(reset)
        action_row.addStretch(1)
        root.addLayout(action_row)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Apply corner-to-corner crop")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _default_points(self):
        w = float(self.display_pixmap.width())
        h = float(self.display_pixmap.height())
        # A generous initial quadrilateral avoids claiming a detected boundary.
        inset_x = max(4.0, w * 0.04)
        inset_y = max(4.0, h * 0.04)
        return [
            (inset_x, inset_y),
            (w - inset_x, inset_y),
            (w - inset_x, h - inset_y),
            (inset_x, h - inset_y),
        ]

    def reset_points(self):
        for handle, (x, y) in zip(self.handles, self._default_points()):
            handle.setPos(x, y)
        self.refresh_polygon()

    def refresh_polygon(self):
        if not self.handles:
            return
        points = [
            QPointF(handle.pos().x(), handle.pos().y())
            for handle in self.handles
        ]
        self.polygon_item.setPolygon(QPolygonF(points))

    def original_points(self):
        points = []
        for handle in self.handles:
            x = min(max(handle.pos().x(), 0.0), float(self.display_pixmap.width()))
            y = min(max(handle.pos().y(), 0.0), float(self.display_pixmap.height()))
            points.append((x * self.scale_x, y * self.scale_y))
        return points
