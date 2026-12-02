"""Grid repaint cost and cached labels must not change drawing geometry."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QApplication, QGraphicsScene, QGraphicsView, QStyleOptionGraphicsItem

from gft_opto.gui.symbols import BusItem, CircuitBreakerItem
from gft_opto.gui.workspace import WorkspaceGridItem

APP = QApplication.instance() or QApplication([])


class WorkspaceRendering(unittest.TestCase):
    def render_grid(self, item, exposed):
        image = QImage(400, 300, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(QColor("white"))
        painter = QPainter(image)
        painter.translate(50, 50)
        painter.setClipRect(exposed)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QPen(QColor("magenta"), 3))
        option = QStyleOptionGraphicsItem()
        option.exposedRect = exposed
        item.paint(painter, option)
        self.assertTrue(painter.testRenderHint(QPainter.RenderHint.Antialiasing))
        self.assertEqual(painter.pen().color(), QColor("magenta"))
        self.assertEqual(painter.pen().widthF(), 3)
        painter.end()
        return image

    def test_partial_repaints_keep_grid_alignment_with_negative_sheet_origin(self):
        grid = WorkspaceGridItem(QRectF(-50, -50, 300, 200))
        full = self.render_grid(grid, grid.boundingRect())
        partial = self.render_grid(grid, QRectF(-24, -24, 160, 120))
        for x in range(35, 180):
            for y in range(35, 135):
                self.assertEqual(partial.pixel(x, y), full.pixel(x, y))
        # Known grid positions relative to the sheet, not the viewport.
        self.assertEqual(full.pixelColor(50, 67), QColor("#d9e2ec"))
        self.assertEqual(full.pixelColor(125, 67), QColor("#9fb3c8"))
        self.assertEqual(full.pixelColor(67, 67), QColor("white"))

    def test_large_sheet_only_builds_lines_near_the_exposed_area(self):
        grid = WorkspaceGridItem(QRectF(-100000, -100000, 200000, 200000))
        self.render_grid(grid, QRectF(0, 0, 100, 100))
        self.assertLess(sum(len(lines) for lines in grid._line_cache[1:]), 30)
        grid.set_grid_rect(QRectF(-45, -45, 300, 200))
        shifted = self.render_grid(grid, QRectF(-45, -45, 300, 200))
        self.assertEqual(shifted.pixelColor(55, 67), QColor("#d9e2ec"))
        self.assertEqual(shifted.pixelColor(50, 67), QColor("white"))

    def test_grid_reuses_device_cache_and_invalidates_it_after_sheet_resize(self):
        class CountingGrid(WorkspaceGridItem):
            paints = 0

            def paint(self, *args):
                self.paints += 1
                super().paint(*args)

        scene = QGraphicsScene()
        grid = CountingGrid(QRectF(0, 0, 200, 150))
        scene.addItem(grid)
        view = QGraphicsView(scene)
        try:
            view.resize(400, 300)
            view.show()
            APP.processEvents()
            view.viewport().repaint()
            count = grid.paints
            self.assertGreater(count, 0)
            for _ in range(10):
                view.viewport().repaint()
            self.assertEqual(grid.paints, count)
            grid.set_grid_rect(QRectF(0, 0, 225, 175))
            APP.processEvents()
            view.viewport().repaint()
            self.assertGreater(grid.paints, count)
        finally:
            view.close()
            view.deleteLater()
            APP.processEvents()

    def test_label_candidates_follow_renames_scale_and_bus_length(self):
        item = CircuitBreakerItem()
        item.display_id = "CB-1"
        initial = item._candidate_label_rects()
        item.setPos(QPointF(500, 300))
        self.assertEqual(item._candidate_label_rects(), initial)
        item.display_id = "A much longer equipment identifier"
        self.assertGreater(item._candidate_label_rects()[0].width(), initial[0].width())
        item.set_scale_factor(2)
        fresh = CircuitBreakerItem()
        fresh.display_id = item.display_id
        fresh.set_scale_factor(2)
        self.assertEqual(item._candidate_label_rects(), fresh._candidate_label_rects())
        bus = BusItem()
        bus.display_id = "BUS"
        before = bus._candidate_label_rects()
        bus.set_end_base_x("right", 300)
        fresh_bus = BusItem()
        fresh_bus.display_id = "BUS"
        fresh_bus.set_end_base_x("right", 300)
        self.assertNotEqual(bus._candidate_label_rects(), before)
        self.assertEqual(bus._candidate_label_rects(), fresh_bus._candidate_label_rects())
