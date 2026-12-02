"""Corner grips for resizing workspace panels without changing the drawing."""

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication, QGroupBox, QLabel, QScrollArea, QSplitter, QStyle,
    QStyleOptionGroupBox, QWidget,
)
from gft_opto.gui.theme import readable_palette, ui_font


class PanelCornerGrip(QWidget):
    clicked = Signal()
    drag_started = Signal()
    dragged = Signal(QPoint)

    def __init__(self, corner, parent):
        super().__init__(parent)
        self.corner = corner
        self._origin = None
        self._dragging = False
        self._hovered = False
        self.setFixedSize(16, 16)
        self.setCursor(Qt.CursorShape.SizeFDiagCursor if corner in ("bottom_right", "top_left")
                       else Qt.CursorShape.SizeBDiagCursor)
        self.setToolTip("Click to minimize or restore; hold and drag to resize")
        self.setAccessibleName("Resize panel")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._origin = event.globalPosition().toPoint()
            self._dragging = False
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._origin is not None:
            self._move_drag(event.globalPosition().toPoint() - self._origin)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._origin is not None:
            self._move_drag(event.globalPosition().toPoint() - self._origin)
            if not self._dragging:
                self.clicked.emit()
            self._origin = None
            self._dragging = False
            self.update()
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def _move_drag(self, delta):
        if not self._dragging:
            if delta.manhattanLength() < QApplication.startDragDistance():
                return
            self._dragging = True
            self.drag_started.emit()
            self.update()
        self.dragged.emit(delta)

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        if not (self._hovered or self._dragging):
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#006a4e" if self.underMouse() else "#94a3b8"), 2))
        if self.corner == "bottom_left":
            painter.translate(self.width(), 0)
            painter.scale(-1, 1)
        elif self.corner == "top_left":
            painter.translate(self.width(), self.height())
            painter.scale(-1, -1)
        elif self.corner == "top_right":
            painter.translate(0, self.height())
            painter.scale(1, -1)
        for offset in (0, 4, 8):
            painter.drawLine(4 + offset, 14, 14, 4 + offset)


class ResizablePanel(QWidget):
    """Keep a corner grip outside a panel's controls and scrollbars.

    Left and center panels may also shorten independently within their column.
    The right panels share their height through the containing splitter.
    """

    def __init__(self, content, corner="bottom_right", parent=None, *, title="Panel"):
        super().__init__(parent)
        self.setPalette(readable_palette(self.palette()))
        self.setAutoFillBackground(True)
        self.content = content
        content.setParent(self)
        self.corner = corner
        self.content_height = None
        self.left_inset = self.right_inset = self.top_inset = 0
        self.is_minimized = False
        self._restore_sizes = None
        self._restore_max_height = self.maximumHeight()
        self.minimized_bar = QLabel(title, self)
        self.minimized_bar.setStyleSheet(
            "QLabel { background: #ffffff; color: #1f2933; border: 1px solid #d9e2ec; "
            "border-radius: 6px; padding: 5px; }")
        self.minimized_bar.hide()
        self.title_source = content if isinstance(content, QGroupBox) else content.findChild(QGroupBox)
        if self.title_source is not None:
            self.minimized_bar.setText(self.title_source.title())
        self.grips = {name: PanelCornerGrip(name, self) for name in
                      ("top_left", "top_right", "bottom_left", "bottom_right")}
        self.grip = self.grips[corner]
        for grip in self.grips.values():
            grip.clicked.connect(self.toggle_minimized)
        if self.title_source is not None:
            self.title_source.installEventFilter(self)
        if isinstance(content, QScrollArea):
            content.verticalScrollBar().valueChanged.connect(self._position_grips)
            content.horizontalScrollBar().valueChanged.connect(self._position_grips)

    def eventFilter(self, watched, event):
        if watched is self.title_source and event.type() in (
                QEvent.Type.Resize, QEvent.Type.Move, QEvent.Type.StyleChange):
            self._position_grips()
        return super().eventFilter(watched, event)

    def _match_title_font(self):
        if self.title_source is not None:
            self.title_source.ensurePolished()
            font = self.title_source.font()
        else:
            font = ui_font(11)
            font.setBold(True)
        self.minimized_bar.setFont(font)
        self.minimized_bar.setStyleSheet(
            "QLabel { background: #ffffff; color: #1f2933; border: 1px solid #d9e2ec; "
            "border-radius: 6px; padding: 5px; "
            f"font-size: {font.pointSizeF():g}pt; font-weight: {'bold' if font.bold() else 'normal'}; "
            f"font-style: {'italic' if font.italic() else 'normal'}; }}")

    def toggle_minimized(self):
        parent = self.parentWidget()
        vertical = isinstance(parent, QSplitter) and parent.orientation() == Qt.Orientation.Vertical
        if not self.is_minimized:
            self._match_title_font()
            if vertical:
                self._restore_sizes = parent.sizes()
                self._restore_max_height = self.maximumHeight()
            self.is_minimized = True
            self.content.hide()
            self.minimized_bar.show()
            if vertical:
                self.setMaximumHeight(42)
        else:
            self.is_minimized = False
            self.minimized_bar.hide()
            self.content.show()
            if vertical:
                self.setMaximumHeight(self._restore_max_height)
        self.updateGeometry()
        if vertical and self._restore_sizes is not None:
            # Refresh cached minimum sizes before restoring several panels in
            # one event cycle; a previously minimized panel can now grow again.
            parent.refresh()
            sizes = list(self._restore_sizes)
            if self.is_minimized:
                index = parent.indexOf(self)
                other = 1 - index
                sizes[other] += sizes[index] - 42
                sizes[index] = 42
            parent.setSizes(sizes)
        self._position_content()

    def sizeHint(self):
        if self.is_minimized:
            return QSize(self.minimized_bar.sizeHint().width() + 10, 42)
        return self.content.sizeHint() + QSize(10, 10)

    def minimumSizeHint(self):
        if self.is_minimized:
            return QSize(80, 42)
        return self.content.minimumSizeHint().expandedTo(self.content.minimumSize()) + QSize(10, 10)

    def set_content_height(self, height):
        self.content_height = max(180, height)
        self._position_content()

    def resizeEvent(self, event):
        self._position_content()
        super().resizeEvent(event)

    def _position_content(self):
        minimum = self.content.minimumSizeHint().expandedTo(self.content.minimumSize())
        top = 5 + (0 if self.is_minimized else min(self.top_inset, max(0, self.height() - 10 - minimum.height())))
        bottom = 5
        left = 5 + min(self.left_inset, max(0, self.width() - 10 - minimum.width()))
        right = 5 + min(self.right_inset, max(0, self.width() - left - 5 - minimum.width()))
        available = max(0, self.height() - top - bottom)
        height = (min(available, 32) if self.is_minimized else
                  min(available, self.content_height) if self.content_height is not None else available)
        target = self.minimized_bar if self.is_minimized else self.content
        target.setGeometry(QRect(left, top, max(0, self.width() - left - right), height))
        self._position_grips()

    def _position_grips(self, *_):
        target = self.minimized_bar if self.is_minimized else self.content
        rect = target.geometry().adjusted(-5, -5, 5, 5)
        if not self.is_minimized and self.title_source is not None:
            # A group box reserves space above its border for the title. Anchor
            # grips to the styled frame, rather than that invisible title margin.
            option = QStyleOptionGroupBox()
            self.title_source.initStyleOption(option)
            frame = self.title_source.style().subControlRect(
                QStyle.ComplexControl.CC_GroupBox, option,
                QStyle.SubControl.SC_GroupBoxFrame, self.title_source)
            frame.moveTopLeft(self.title_source.mapTo(self, frame.topLeft()))
            visible = frame.intersected(target.geometry())
            if not visible.isEmpty():
                rect = visible.adjusted(-5, -5, 5, 5)
        for corner, grip in self.grips.items():
            x = rect.left() if corner.endswith("left") else rect.right() + 1 - grip.width()
            y = rect.top() if corner.startswith("top") else rect.bottom() + 1 - grip.height()
            grip.move(x, y)
            grip.raise_()

    def resize_local_edge(self, edge, rect, delta):
        """Resize an outer edge within its column when no neighbor can move."""
        minimum = self.content.minimumSizeHint().expandedTo(self.content.minimumSize())
        width, height = max(120, minimum.width()), max(180, minimum.height())
        if edge == "left":
            left = max(5, min(rect.left() + delta, rect.right() + 1 - width))
            self.left_inset = left - 5
        elif edge == "right":
            right = min(self.width() - 6, max(rect.right() + delta, rect.left() + width - 1))
            self.right_inset = self.width() - 6 - right
        elif edge == "top":
            top = max(5, min(rect.top() + delta, rect.bottom() + 1 - height))
            self.top_inset = top - 5
            self.content_height = rect.bottom() + 1 - top
        else:
            self.content_height = max(height, min(rect.height() + delta, self.height() - rect.top() - 5))
        self._position_content()
