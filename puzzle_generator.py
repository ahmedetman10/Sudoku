"""
Random Sudoku Puzzle Generator and Unified Backend Controller.

Uses randomized Backtracking to build solvable puzzles at Easy, Intermediate,
and Hard levels, and exposes a clean backend controller for:
- Mode 1: AI agent solving a generated puzzle
- Mode 2: User inputs a custom board -> validate via Backtracking -> AI solves
- Bonus : Interactive mode where each user entry is checked against constraints
"""

import random
from typing import Dict, List, Optional

from csp_solver import SudokuCSPSolver
from sudoku_board import EMPTY, GRID_SIZE, SudokuBoard


# number of empty cells to dig out for each difficulty level
DIFFICULTY_HOLES: Dict[str, int] = {
    "easy": 35,
    "intermediate": 46,
    "hard": 54,
}


class PuzzleGenerator:
    """
    take care here:
    >> we first fill a complete valid 9x9 board using randomized backtracking
    >> then we remove cells one by one while ensuring the puzzle stays solvable
       (and uniquely solvable when ensure_unique=True)
    """

    def __init__(self, solver: Optional[SudokuCSPSolver] = None) -> None:
        self.solver = solver if solver is not None else SudokuCSPSolver()

    def _fill_board_random(self, board: SudokuBoard) -> bool:
        # recursive backtracking with shuffled digits 1..9 to get a random full board
        for r in range(GRID_SIZE):
            for c in range(GRID_SIZE):
                if board.grid[r][c] == EMPTY:
                    digits = list(range(1, 10))
                    random.shuffle(digits)
                    # shuffling digits ensures we get a different puzzle every run
                    for val in digits:
                        if board.is_valid_move(r, c, val):
                            board.grid[r][c] = val
                            if self._fill_board_random(board):
                                return True
                            board.grid[r][c] = EMPTY
                    return False
        return True

    def generate(
        self,
        difficulty: str = "intermediate",
        ensure_unique: bool = True,
        seed: Optional[int] = None,
    ) -> SudokuBoard:
        # generates a random solvable sudoku board for the requested difficulty
        if seed is not None:
            random.seed(seed)

        level = difficulty.lower()
        if level not in DIFFICULTY_HOLES:
            raise ValueError(
                f"Unknown difficulty '{difficulty}'. Use: easy, intermediate, or hard."
            )

        target_holes = DIFFICULTY_HOLES[level]
        board = SudokuBoard()
        self._fill_board_random(board)

        # pick random cell positions to clear
        positions = [(r, c) for r in range(GRID_SIZE) for c in range(GRID_SIZE)]
        random.shuffle(positions)

        removed = 0
        for r, c in positions:
            if removed >= target_holes:
                break

            backup = board.grid[r][c]
            board.grid[r][c] = EMPTY

            # verify puzzle is still solvable (and has a unique solution if requested)
            if ensure_unique:
                ok = self.solver.count_solutions(board, limit=2) == 1
            else:
                ok = self.solver.is_solvable(board)

            if ok:
                removed += 1
            else:
                # put the number back if removing it broke solvability/uniqueness
                board.grid[r][c] = backup

        # return a fresh SudokuBoard so initial_fixed marks all remaining clues
        return SudokuBoard(board.to_matrix())


class SudokuBackend:
    """
    take care here:
    >> this is the main interface your GUI (Tkinter / PyQt / Flask / React) talks to
    >> keeps all game state, Mode 1, Mode 2, and Bonus interactive logic in one place
    """

    def __init__(self) -> None:
        self.solver = SudokuCSPSolver()
        self.generator = PuzzleGenerator(self.solver)
        self.board: SudokuBoard = SudokuBoard()

    # --- Mode 1: Generate puzzle & let AI solve it ---

    def new_random_game(
        self, difficulty: str = "intermediate", seed: Optional[int] = None
    ) -> Dict[str, object]:
        # creates a new solvable board and returns its state for the GUI
        self.board = self.generator.generate(difficulty=difficulty, seed=seed)
        return {
            "difficulty": difficulty,
            "board": self.board.to_dict(),
        }

    def solve_current_board(self) -> Dict[str, object]:
        # runs AC-3 (+ MAC if needed) on the active board and returns full trace
        result = self.solver.solve(self.board)
        if result["solved"]:
            self.board = SudokuBoard(result["board"])  # type: ignore[arg-type]
        return result

    # --- Mode 2: User inputs custom board -> Validate -> AI solves ---

    def load_user_board(self, grid: List[List[int]]) -> Dict[str, object]:
        # loads user-provided 9x9 matrix and validates solvability with Backtracking
        try:
            candidate = SudokuBoard(grid)
        except ValueError as err:
            return {"valid": False, "solvable": False, "error": str(err)}

        if not candidate.is_valid_board():
            return {
                "valid": False,
                "solvable": False,
                "error": "Input board has duplicate numbers in a row, column, or 3x3 box.",
            }

        # use backtracking to guarantee the user's puzzle is actually solvable
        if not self.solver.is_solvable(candidate):
            return {
                "valid": True,
                "solvable": False,
                "error": "Input board follows rules locally, but has no valid solution.",
            }

        self.board = candidate
        return {
            "valid": True,
            "solvable": True,
            "error": None,
            "board": self.board.to_dict(),
        }

    # --- Bonus: Interactive Mode (User fills board cell by cell) ---

    def place_user_number(
        self,
        row: int,
        col: int,
        val: int,
        check_solvability: bool = True,
    ) -> Dict[str, object]:
        # validates a single interactive move from the user and reports any violation
        if not self.board.is_in_bounds(row, col):
            return {"accepted": False, "reason": "Cell coordinates out of bounds."}

        if self.board.is_fixed(row, col):
            return {"accepted": False, "reason": "Cannot modify an initial clue cell."}

        # allow user to erase a cell by passing 0
        if val == EMPTY:
            self.board.clear_cell(row, col)
            return {
                "accepted": True,
                "conflicts": [],
                "solvable": True,
                "is_solved": self.board.is_solved(),
                "board": self.board.to_dict(),
            }

        if not (1 <= val <= 9):
            return {"accepted": False, "reason": "Value must be between 1 and 9."}

        conflicts = self.board.get_conflicts(row, col, val)
        if conflicts:
            return {
                "accepted": False,
                "reason": "Move violates Sudoku row/column/box constraints.",
                "conflicts": conflicts,
                "solvable": None,
                "board": self.board.to_dict(),
            }

        # tentatively apply move and check if the puzzle remains solvable
        self.board.set_cell(row, col, val)
        still_solvable = True
        if check_solvability:
            still_solvable = self.solver.is_solvable(self.board)

        return {
            "accepted": True,
            "conflicts": [],
            "solvable": still_solvable,
            "is_solved": self.board.is_solved(),
            "board": self.board.to_dict(),
        }

    # --- Report Helper: Compare Easy vs Intermediate vs Hard ---

    def benchmark_difficulties(self, runs_per_level: int = 3) -> Dict[str, Dict[str, object]]:
        # runs sample boards per difficulty and collects solve times & AC-3 stats
        # very handy for building the comparison table required in the report
        summary: Dict[str, Dict[str, object]] = {}
        for level in ("easy", "intermediate", "hard"):
            times: List[float] = []
            revisions: List[int] = []
            bt_count = 0

            for i in range(runs_per_level):
                puzzle = self.generator.generate(difficulty=level, seed=100 + i)
                res = self.solver.solve(puzzle)
                times.append(float(res["solve_time_ms"]))  # type: ignore[arg-type]
                trace = res["ac3_trace"]  # type: ignore[assignment]
                revisions.append(sum(1 for e in trace if e["type"] == "revise"))
                if res["used_backtracking"]:
                    bt_count += 1

            summary[level] = {
                "runs": runs_per_level,
                "avg_time_ms": round(sum(times) / len(times), 3),
                "avg_ac3_revisions": round(sum(revisions) / len(revisions), 1),
                "used_backtracking_runs": bt_count,
            }
        return summary