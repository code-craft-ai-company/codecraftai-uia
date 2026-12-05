"""
    Display-free tests for :class:`TableElement` and :class:`CellElement`: a cell
    selection that fails on every path is reported (MYT-529), clearing the
    selection deselects the selected cells (MYT-655), and cell input is typed
    literally and cleared with Delete (MYT-140, MYT-829).  The table nodes are
    fakes with the AT-SPI Selection semantics documented in pyatspi.
"""

from ccai import testbase

from ccai.uia.exceptions import InteractionError
from ccai.uia.platforms.linux.wrappers.tableelement import CellElement, TableElement

from ccai.testshared.fakes.uia.fakeelements import FakeAccessibilityAgent, FakeNativeNode, FakeWindowManagerAgent


# A cell that already holds the keyboard focus, so type_keys() types into it.
FOCUSED_STATES = ["visible", "enabled", "focused"]


class _BareTableNode(FakeNativeNode):
    """
        A 'table' that offers neither the Table nor the Selection interface.
    """

    def queryTable(self):  # noqa: N802 - mirrors AT-SPI
        raise NotImplementedError("Table")

    def querySelection(self):  # noqa: N802 - mirrors AT-SPI
        raise NotImplementedError("Selection")


class _Selection:
    """
        AT-SPI Selection semantics over child indexes: ``deselectChild`` takes an
        index into all children, ``deselectSelectedChild`` an index into the
        selection.
    """

    def __init__(self, selected: list, clear_result: bool = True):
        self.selected = sorted(selected)
        self.clear_result = clear_result
        return

    @property
    def nSelectedChildren(self) -> int:  # noqa: N802 - mirrors AT-SPI
        return len(self.selected)

    def deselectChild(self, child_index: int) -> bool:  # noqa: N802 - mirrors AT-SPI
        rtnval = False
        if child_index in self.selected:
            self.selected.remove(child_index)
            rtnval = True
        return rtnval

    def deselectSelectedChild(self, selected_index: int) -> bool:  # noqa: N802 - mirrors AT-SPI
        rtnval = False
        if 0 <= selected_index < len(self.selected):
            del self.selected[selected_index]
            rtnval = True
        return rtnval

    def clearSelection(self) -> bool:  # noqa: N802 - mirrors AT-SPI
        if self.clear_result:
            self.selected = []
        return self.clear_result


class _SelectableTableNode(FakeNativeNode):
    """
        A table node with two selected cells, e.g. C5 and D9 of a 1024-column sheet.
    """

    def __init__(self, name: str, role_name: str, clear_result: bool = True):
        super().__init__(name, role_name)
        self.selection = _Selection([2054, 8195], clear_result=clear_result)
        return

    def querySelection(self) -> _Selection:  # noqa: N802 - mirrors AT-SPI
        return self.selection


def test_select_cell_reports_a_failed_selection():
    """
        When neither the Selection interface nor a click on the cell works,
        ``select_cell`` raises ``InteractionError`` instead of returning normally.
    """
    access = FakeAccessibilityAgent()
    wm = FakeWindowManagerAgent()
    table = TableElement(_BareTableNode("Sheet", "table"), access, wm)

    raised = None
    try:
        table.select_cell(3, 4)
    except InteractionError as xcpt:
        raised = xcpt

    testbase.assert_true(raised is not None, "InteractionError raised")
    testbase.assert_true("(3, 4)" in str(raised), "the cell is named in the message")

    return


def test_clear_selection_deselects_the_selected_cells():
    """
        ``clear_selection`` clears the selection through ``clearSelection``.
    """
    node = _SelectableTableNode("Sheet", "table")
    access = FakeAccessibilityAgent()
    wm = FakeWindowManagerAgent()
    table = TableElement(node, access, wm)

    table.clear_selection()

    testbase.assert_equal(node.selection.selected, [])

    return


def test_clear_selection_falls_back_to_deselecting_by_selection_index():
    """
        When ``clearSelection`` fails, each selected cell is deselected by its index
        in the selection, not by its child index.
    """
    node = _SelectableTableNode("Sheet", "table", clear_result=False)
    access = FakeAccessibilityAgent()
    wm = FakeWindowManagerAgent()
    table = TableElement(node, access, wm)

    table.clear_selection()

    testbase.assert_equal(node.selection.selected, [])

    return


def test_cell_set_text_types_formula_characters_literally():
    """
        A formula is typed literally, followed by Enter (MYT-140).
    """
    wm = FakeWindowManagerAgent()
    access = FakeAccessibilityAgent()
    cell = CellElement(FakeNativeNode("A1", "table cell", states=FOCUSED_STATES), access, wm, 0, 0)

    cell.set_text("=A1+B1^2")

    testbase.assert_equal(wm.sent, [(None, "=A1{+}B1{^}2\n")])

    return


def test_cell_clear_sends_delete():
    """
        ``clear`` selects the cell and presses Delete instead of doing nothing (MYT-829).
    """
    access = FakeAccessibilityAgent()
    wm = FakeWindowManagerAgent()
    cell = CellElement(FakeNativeNode("A1", "table cell", states=FOCUSED_STATES), access, wm, 0, 0)

    cell.clear()

    testbase.assert_equal(len(access.actions), 1)
    testbase.assert_equal(wm.sent, [(None, "{DELETE}")])

    return
