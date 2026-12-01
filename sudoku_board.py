"""
Sudoku Board Representation and Game Mechanics.

Implements a standard 9x9 Sudoku grid with constraint checking, O(1) undo
support, interactive move validation (for bonus mode), and JSON/ASCII export.
"""

from typing import Dict, List, Optional, Tuple


EMPTY = 0
GRID_SIZE = 9
BOX_SIZE = 3

# instead of storing strings or objects per cell, we use ints 0..9 as it is lighter


class SudokuBoard:
    """
    take care here:
    >> grid is 9x9 where 0 means empty cell and 1..9 are filled digits
    >> row 0 is the top row and col 0 is the leftmost column
    >> initial_fixed tracks the original puzzle clues so the user cannot overwrite them
    """

    def __init__(self, initial_grid: Optional[List[List[int]]] = None) -> None:
        if initial_grid is not None:
            if len(initial_grid) != GRID_SIZE or any(
                len(row) != GRID_SIZE for row in initial_grid
            ):
                raise ValueError("Sudoku board must be a 9x9 grid.")
            # copy row by row so we don't mutate the caller's list
            self.grid: List[List[int]] = [row[:] for row in initial_grid]
        else:
            # we start with an empty 9x9 grid
            self.grid = [[EMPTY] * GRID_SIZE for _ in range(GRID_SIZE)]

        # marks which cells came from the initial puzzle (locked cells in interactive mode)
        self.initial_fixed: List[List[bool]] = [
            [self.grid[r][c] != EMPTY for c in range(GRID_SIZE)]
            for r in range(GRID_SIZE)
        ]

        # history stack of (row, col, old_val, new_val) to support O(1) undo
        self.move_history: List[Tuple[int, int, int, int]] = []

    def is_in_bounds(self, row: int, col: int) -> bool:
        # this is imp to not exceed the board boundaries
        return 0 <= row < GRID_SIZE and 0 <= col < GRID_SIZE

    def is_fixed(self, row: int, col: int) -> bool:
        # checks if the cell was part of the initial puzzle
        return self.initial_fixed[row][col]

    def get_conflicts(self, row: int, col: int, val: int) -> List[Tuple[int, int]]:
        # returns all cells in the same row, col, or 3x3 box that already have val
        # very useful for the bonus interactive GUI to highlight wrong inputs
        if val == EMPTY:
            return []

        conflicts: List[Tuple[int, int]] = []

        # check row
        for c in range(GRID_SIZE):
            if c != col and self.grid[row][c] == val:
                conflicts.append((row, c))

        # check column
        for r in range(GRID_SIZE):
            if r != row and self.grid[r][col] == val:
                conflicts.append((r, col))

        # check 3x3 subgrid (box)
        box_r = (row // BOX_SIZE) * BOX_SIZE
        box_c = (col // BOX_SIZE) * BOX_SIZE
        # integer division gives us the top-left corner of the 3x3 box
        for r in range(box_r, box_r + BOX_SIZE):
            for c in range(box_c, box_c + BOX_SIZE):
                if (r != row or c != col) and self.grid[r][c] == val:
                    if (r, c) not in conflicts:
                        conflicts.append((r, c))

        return conflicts

    def is_valid_move(self, row: int, col: int, val: int) -> bool:
        # checks if placing val at (row, col) follows all sudoku rules
        if not self.is_in_bounds(row, col) or not (1 <= val <= 9):
            return False
        return len(self.get_conflicts(row, col, val)) == 0

    def is_valid_board(self) -> bool:
        # validates the whole board (used in Mode 2 when the user enters a custom puzzle)
        for r in range(GRID_SIZE):
            for c in range(GRID_SIZE):
                val = self.grid[r][c]
                if val == EMPTY:
                    continue
                if not (1 <= val <= 9):
                    return False
                if self.get_conflicts(r, c, val):
                    return False
        return True

    def set_cell(self, row: int, col: int, val: int, allow_fixed: bool = False) -> bool:
        # sets a cell value and pushes the change to move_history in O(1)
        if not self.is_in_bounds(row, col) or not (0 <= val <= 9):
            return False
        if not allow_fixed and self.initial_fixed[row][col]:
            return False

        old_val = self.grid[row][col]
        self.grid[row][col] = val
        self.move_history.append((row, col, old_val, val))
        return True

    def clear_cell(self, row: int, col: int, allow_fixed: bool = False) -> bool:
        # helper to erase a cell back to EMPTY (0)
        return self.set_cell(row, col, EMPTY, allow_fixed=allow_fixed)

    def undo_move(self) -> Optional[Tuple[int, int, int, int]]:
        # removes the last move in O(1) using move_history
        if not self.move_history:
            return None
        row, col, old_val, new_val = self.move_history.pop()
        self.grid[row][col] = old_val
        return row, col, old_val, new_val

    ## using set_cell and undo_move makes backtracking and interactive undo fast
    ## as we modify the grid in place instead of cloning the whole board every step

    def get_empty_cells(self) -> List[Tuple[int, int]]:
        # returns coordinates of all unfilled cells
        return [
            (r, c)
            for r in range(GRID_SIZE)
            for c in range(GRID_SIZE)
            if self.grid[r][c] == EMPTY
        ]

    def is_full(self) -> bool:
        # checks if every cell has a non-zero number
        return all(
            self.grid[r][c] != EMPTY
            for r in range(GRID_SIZE)
            for c in range(GRID_SIZE)
        )

    def is_solved(self) -> bool:
        # board is solved only if it is completely full and has no rule violations
        return self.is_full() and self.is_valid_board()

    def clone(self) -> "SudokuBoard":
        # deep copy not reference copy
        copy_board = SudokuBoard(self.grid)
        copy_board.initial_fixed = [row[:] for row in self.initial_fixed]
        copy_board.move_history = self.move_history[:]
        return copy_board

    def to_matrix(self) -> List[List[int]]:
        """
        Return a copy of the 9x9 grid suitable for JSON serialization or GUI rendering.
        """
        return [row[:] for row in self.grid]

    def to_dict(self) -> Dict[str, object]:
        # clean dict payload so a web or desktop GUI can read board state easily
        return {
            "grid": self.to_matrix(),
            "fixed": [row[:] for row in self.initial_fixed],
            "is_solved": self.is_solved(),
        }

    def render_ascii(self) -> str:
        # prints a neat 9x9 board with 3x3 box dividers for terminal testing
        lines = []
        for r in range(GRID_SIZE):
            if r % BOX_SIZE == 0:
                lines.append("+-------+-------+-------+")
            row_parts = []
            for c in range(GRID_SIZE):
                if c % BOX_SIZE == 0:
                    row_parts.append("|")
                val = self.grid[r][c]
                row_parts.append(str(val) if val != EMPTY else ".")
            row_parts.append("|")
            lines.append(" ".join(row_parts))
        lines.append("+-------+-------+-------+")
        return "\n".join(lines)
