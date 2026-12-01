# Dialog for the station's DC supplies (batteries): their names and nominal voltages.

"""Edit the list of DC supplies that breaker coils and other loads are assigned to."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QLabel,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from gft_opto.gui import messages
from gft_opto.gui.theme import SCROLLBAR_STYLE, readable_palette, ui_font
from gft_opto.logic.dc_supplies import DEFAULT_VOLTAGE_V, name_key, validate_supplies

# Each name cell remembers the name the supply had when the dialog opened, so
# that a rename can be carried to the coils and loads that use it.
ORIGINAL_NAME = Qt.ItemDataRole.UserRole
MAX_LISTED_USERS = 4


class DcSuppliesDialog(QDialog):
    """On OK, ``supplies`` holds the new list and ``renames`` maps old names to new."""

    def __init__(self, supplies, users, parent=None):
        super().__init__(parent)
        self.setWindowTitle("DC Supplies")
        self.setFont(ui_font())
        self.setPalette(readable_palette(self.palette()))
        self.setStyleSheet("""
            QDialog { background-color: #f4f6f8; color: #1f2933; }
            QLabel, QTableWidget, QHeaderView, QLineEdit, QPushButton {
                font-size: 10pt; font-style: normal;
            }
            QLabel { color: #1f2933; background: transparent; }
            QTableWidget, QLineEdit {
                background-color: #ffffff; color: #1f2933;
                selection-background-color: #006a4e; selection-color: #ffffff;
            }
            QHeaderView::section, QTableCornerButton::section {
                background-color: #e8edf2; color: #1f2933;
                border: 1px solid #cbd2d9; padding: 5px;
            }
            QHeaderView { background-color: #e8edf2; color: #1f2933; }
            QPushButton {
                background-color: #006a4e; color: #ffffff;
                border: none; border-radius: 6px; padding: 6px 12px;
            }
            QPushButton:disabled { background-color: #d9e2ec; color: #52606d; }
        """ + SCROLLBAR_STYLE)
        self.resize(460, 340)
        self.users = users
        self.supplies = None
        self.renames = {}
        layout = QVBoxLayout(self)
        intro = QLabel(
            "List each battery or other DC supply in the station. Totals are calculated "
            "separately for each supply, even when two supplies have the same voltage. "
            "The voltage is shown in the reports; it does not change any current.")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.table = QTableWidget(0, 2)
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.setHorizontalHeaderLabels(["Name", "Voltage (V)"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        for entry in supplies:
            self._add_row(entry["name"], entry["voltage_V"], entry["name"])
        layout.addWidget(self.table, 1)
        row_buttons = QHBoxLayout()
        self.add_button = QPushButton("Add Supply")
        self.add_button.clicked.connect(self.add_supply)
        self.remove_button = QPushButton("Remove Supply")
        self.remove_button.clicked.connect(self.remove_supply)
        row_buttons.addWidget(self.add_button)
        row_buttons.addWidget(self.remove_button)
        row_buttons.addStretch(1)
        layout.addLayout(row_buttons)
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setStyleSheet("color: #b42318;")
        layout.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept_changes)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _add_row(self, name, voltage, original=None):
        row = self.table.rowCount()
        self.table.insertRow(row)
        name_item = QTableWidgetItem(name)
        name_item.setData(ORIGINAL_NAME, original)
        self.table.setItem(row, 0, name_item)
        self.table.setItem(row, 1, QTableWidgetItem(f"{voltage:g}"))
        return row

    def _names(self):
        return [self.table.item(row, 0).text().strip() for row in range(self.table.rowCount())]

    def add_supply(self):
        taken = {name_key(name) for name in self._names()}
        number = 1
        while name_key(f"DC {number}") in taken:
            number += 1
        voltage = DEFAULT_VOLTAGE_V
        if self.table.rowCount():
            try:
                voltage = float(self.table.item(self.table.rowCount() - 1, 1).text())
            except ValueError:
                pass
        row = self._add_row(f"DC {number}", voltage)
        self.table.selectRow(row)
        self.table.editItem(self.table.item(row, 0))
        self.error.clear()

    def remove_supply(self):
        row = self.table.currentRow()
        if row < 0:
            return
        if self.table.rowCount() == 1:
            self.error.setText(messages.DC_SUPPLIES_LAST)
            return
        original = self.table.item(row, 0).data(ORIGINAL_NAME)
        users = self.users.get(original, []) if original else []
        if users:
            listed = ", ".join(users[:MAX_LISTED_USERS])
            if len(users) > MAX_LISTED_USERS:
                listed += f" and {len(users) - MAX_LISTED_USERS} more"
            self.error.setText(messages.DC_SUPPLIES_IN_USE.format(original, listed))
            return
        self.table.removeRow(row)
        self.error.clear()

    def accept_changes(self):
        # Commit a cell that is still being edited.
        self.table.setCurrentCell(-1, -1)
        entries, renames = [], {}
        for row in range(self.table.rowCount()):
            name = self.table.item(row, 0).text().strip()
            text = self.table.item(row, 1).text().strip().removesuffix("V").strip()
            try:
                voltage = float(text)
            except ValueError:
                voltage = None
            entries.append({"name": name, "voltage_V": voltage})
            original = self.table.item(row, 0).data(ORIGINAL_NAME)
            if original and original != name:
                renames[original] = name
        try:
            self.supplies = validate_supplies(entries)
        except ValueError as error:
            self.error.setText(str(error))
            return
        self.renames = renames
        self.accept()
