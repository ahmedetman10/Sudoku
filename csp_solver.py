"""
Sudoku CSP Solver using Arc Consistency (AC-3) and Backtracking.

Models Sudoku as a Constraint Satisfaction Problem (CSP):
- Variables: all 81 cells (row, col)
- Domains: {1..9} for empty cells, {val} for pre-filled cells
- Constraints: binary not-equal arcs across every row, column, and 3x3 subgrid

Logs every AC-3 revision and domain reduction so the GUI can animate the AI
solving process and the report can display Arc Consistency trees.
"""

from collections import deque
import time
from typing import Deque, Dict, List, Optional, Set, Tuple

from sudoku_board import BOX_SIZE, EMPTY, GRID_SIZE, SudokuBoard


Cell = Tuple[int, int]
Arc = Tuple[Cell, Cell]
Domains = Dict[Cell, List[int]]


class SudokuCSPSolver:
    """
    take care here:
    >> neighbors and arcs are precomputed once since the 9x9 sudoku graph never changes
    >> AC-3 alone solves easy/intermediate boards; for hard boards we combine AC-3
       with backtracking (MAC) so every solvable puzzle is guaranteed to be solved
    >> ac3_trace records every domain reduction to show the Arc Consistency tree
    """

    def __init__(self) -> None:
        self.variables: List[Cell] = [
            (r, c) for r in range(GRID_SIZE) for c in range(GRID_SIZE)
        ]
        # precompute peers (neighbors) for each cell so we don't rebuild them every call
        self.neighbors: Dict[Cell, Set[Cell]] = self._build_neighbors()
        # build all directed binary constraint arcs (Xi, Xj)
        self.all_arcs: List[Arc] = [
            (xi, xj) for xi in self.variables for xj in self.neighbors[xi]
        ]

    def _build_neighbors(self) -> Dict[Cell, Set[Cell]]:
        # for each cell, collect all other cells in its row, column, and 3x3 box
        neighbors: Dict[Cell, Set[Cell]] = {}
        for r, c in self.variables:
            peers: Set[Cell] = set()

            # same row and same column
            for i in range(GRID_SIZE):
                if i != c:
                    peers.add((r, i))
                if i != r:
                    peers.add((i, c))

            # same 3x3 subgrid
            box_r = (r // BOX_SIZE) * BOX_SIZE
            box_c = (c // BOX_SIZE) * BOX_SIZE
            for br in range(box_r, box_r + BOX_SIZE):
                for bc in range(box_c, box_c + BOX_SIZE):
                    if (br, bc) != (r, c):
                        peers.add((br, bc))

            neighbors[(r, c)] = peers
        return neighbors

    def init_domains(self, board: SudokuBoard) -> Domains:
        # initial domain reduction step from the assignment spec:
        # pre-filled cell -> singleton domain [val], empty cell -> [1..9]
        domains: Domains = {}
        for r, c in self.variables:
            val = board.grid[r][c]
            if val != EMPTY:
                domains[(r, c)] = [val]
            else:
                domains[(r, c)] = list(range(1, 10))
        return domains

    def revise(
        self,
        domains: Domains,
        xi: Cell,
        xj: Cell,
        trace: Optional[List[Dict[str, object]]] = None,
        depth: int = 0,
    ) -> bool:
        # checks if any value in domain(Xi) has no consistent value in domain(Xj)
        # in sudoku, consistent means y != x
        revised = False
        to_remove: List[int] = []

        for x in domains[xi]:
            # check if there is at least one value y in domain(Xj) with y != x
            if not any(y != x for y in domains[xj]):
                to_remove.append(x)

        if to_remove:
            for val in to_remove:
                domains[xi].remove(val)
            revised = True

            # record the revision so we can show the AC-3 tree in GUI and report
            if trace is not None:
                trace.append(
                    {
                        "type": "revise",
                        "depth": depth,
                        "arc": (xi, xj),
                        "removed": to_remove,
                        "remaining_domain": domains[xi][:],
                    }
                )

        return revised

    def ac3(
        self,
        domains: Domains,
        queue: Optional[Deque[Arc]] = None,
        trace: Optional[List[Dict[str, object]]] = None,
        depth: int = 0,
    ) -> bool:
        # iteratively enforces arc consistency on all arcs until no changes remain
        if queue is None:
            queue = deque(self.all_arcs)

        while queue:
            xi, xj = queue.popleft()
            if self.revise(domains, xi, xj, trace=trace, depth=depth):
                # if a domain becomes empty, this board/branch has no solution
                if len(domains[xi]) == 0:
                    if trace is not None:
                        trace.append(
                            {
                                "type": "wipeout",
                                "depth": depth,
                                "cell": xi,
                                "trigger_arc": (xi, xj),
                            }
                        )
                    return False

                # re-queue all neighbors Xk of Xi (except Xj) since Xi's domain shrank
                added_arcs: List[Arc] = []
                for xk in self.neighbors[xi]:
                    if xk != xj:
                        arc = (xk, xi)
                        queue.append(arc)
                        added_arcs.append(arc)

                # attach the newly queued arcs to the revise entry we just logged
                if trace is not None and trace:
                    trace[-1]["added_arcs"] = added_arcs

        return True

    ## AC-3 prunes inconsistent values early; if every domain shrinks to size 1,
    ## we solve the board directly without even needing to guess any cell

    def _apply_singletons(
        self,
        board: SudokuBoard,
        domains: Domains,
        solve_steps: List[Dict[str, object]],
        source: str = "ac3",
    ) -> int:
        # update sudoku grid for every empty cell that now has a singleton domain
        assigned_count = 0
        for (r, c), dom in domains.items():
            if board.grid[r][c] == EMPTY and len(dom) == 1:
                val = dom[0]
                board.grid[r][c] = val
                assigned_count += 1
                solve_steps.append(
                    {
                        "row": r,
                        "col": c,
                        "val": val,
                        "source": source,
                    }
                )
        return assigned_count

    def _select_mrv_cell(self, domains: Domains) -> Optional[Cell]:
        # MRV heuristic: pick the unassigned cell with the smallest domain (> 1)
        # helps backtracking fail fast instead of branching on big domains
        candidates = [cell for cell, dom in domains.items() if len(dom) > 1]
        if not candidates:
            return None
        return min(candidates, key=lambda cell: len(domains[cell]))

    def _mac_backtrack(
        self,
        domains: Domains,
        trace: List[Dict[str, object]],
        solve_steps: List[Dict[str, object]],
        depth: int,
    ) -> Optional[Domains]:
        # Maintaining Arc Consistency (MAC): combine backtracking with AC-3
        # only called when pure AC-3 cannot reduce the board any further (hard puzzles)
        cell = self._select_mrv_cell(domains)
        if cell is None:
            # all domains are singletons -> solution found
            return domains

        for val in domains[cell]:
            # deep copy domains for this branch so backtracking restores cleanly
            next_domains: Domains = {k: v[:] for k, v in domains.items()}
            next_domains[cell] = [val]

            trace.append(
                {
                    "type": "branch",
                    "depth": depth,
                    "cell": cell,
                    "guess": val,
                }
            )
            solve_steps.append(
                {
                    "row": cell[0],
                    "col": cell[1],
                    "val": val,
                    "source": "backtrack_guess",
                }
            )

            # propagate this guess using AC-3 only on arcs pointing to this cell
            queue: Deque[Arc] = deque((xk, cell) for xk in self.neighbors[cell])
            if self.ac3(next_domains, queue=queue, trace=trace, depth=depth + 1):
                result = self._mac_backtrack(
                    next_domains, trace, solve_steps, depth + 1
                )
                if result is not None:
                    return result

            # branch failed, log backtrack so GUI can visualize undoing the guess
            solve_steps.append(
                {
                    "row": cell[0],
                    "col": cell[1],
                    "val": EMPTY,
                    "source": "backtrack_undo",
                }
            )

        return None

    def solve(self, board: SudokuBoard) -> Dict[str, object]:
        """
        Main CSP solver: runs AC-3 + singleton updates first, then falls back
        to MAC (AC-3 + Backtracking) if needed for harder boards.
        """
        start_time = time.perf_counter()
        work_board = board.clone()
        trace: List[Dict[str, object]] = []
        solve_steps: List[Dict[str, object]] = []

        # quick check before running AC-3
        if not work_board.is_valid_board():
            elapsed_ms = (time.perf_counter() - start_time) * 1000
            return {
                "solved": False,
                "error": "Initial board violates Sudoku constraints.",
                "board": work_board.to_matrix(),
                "solve_steps": [],
                "ac3_trace": [],
                "used_backtracking": False,
                "solve_time_ms": round(elapsed_ms, 3),
            }

        domains = self.init_domains(work_board)

        # repeat enforcing AC-3 and updating the grid until no more changes
        while True:
            consistent = self.ac3(domains, trace=trace, depth=0)
            if not consistent:
                elapsed_ms = (time.perf_counter() - start_time) * 1000
                return {
                    "solved": False,
                    "error": "Board is unsolvable (AC-3 detected an empty domain).",
                    "board": work_board.to_matrix(),
                    "solve_steps": solve_steps,
                    "ac3_trace": trace,
                    "used_backtracking": False,
                    "solve_time_ms": round(elapsed_ms, 3),
                }

            assigned = self._apply_singletons(work_board, domains, solve_steps, "ac3")
            if work_board.is_full() or assigned == 0:
                break

        used_backtracking = False

        # if board still has empty cells after pure AC-3, run MAC backtracking
        if not work_board.is_full():
            used_backtracking = True
            final_domains = self._mac_backtrack(domains, trace, solve_steps, depth=1)
            if final_domains is None:
                elapsed_ms = (time.perf_counter() - start_time) * 1000
                return {
                    "solved": False,
                    "error": "Board has no valid solution.",
                    "board": work_board.to_matrix(),
                    "solve_steps": solve_steps,
                    "ac3_trace": trace,
                    "used_backtracking": True,
                    "solve_time_ms": round(elapsed_ms, 3),
                }
            # fill remaining cells from the final solved domains
            self._apply_singletons(work_board, final_domains, solve_steps, "ac3_mac")

        elapsed_ms = (time.perf_counter() - start_time) * 1000
        return {
            "solved": work_board.is_solved(),
            "error": None,
            "board": work_board.to_matrix(),
            "solve_steps": solve_steps,
            "ac3_trace": trace,
            "used_backtracking": used_backtracking,
            "solve_time_ms": round(elapsed_ms, 3),
        }

    # --- Pure Backtracking (Required for Input Validation & Puzzle Generation) ---

    def _find_best_empty(self, board: SudokuBoard) -> Optional[Tuple[int, int, List[int]]]:
        # picks the empty cell with the fewest valid candidates (speeds up validation)
        best_cell: Optional[Tuple[int, int, List[int]]] = None
        for r in range(GRID_SIZE):
            for c in range(GRID_SIZE):
                if board.grid[r][c] == EMPTY:
                    candidates = [
                        v for v in range(1, 10) if board.is_valid_move(r, c, v)
                    ]
                    if not candidates:
                        # dead end right away
                        return (r, c, [])
                    if best_cell is None or len(candidates) < len(best_cell[2]):
                        best_cell = (r, c, candidates)
                        if len(candidates) == 1:
                            return best_cell
        return best_cell

    def backtrack_solve(self, board: SudokuBoard) -> bool:
        # solves the board in place using backtracking; returns True if solvable
        best = self._find_best_empty(board)
        if best is None:
            # no empty cells left -> solved
            return True

        r, c, candidates = best
        for val in candidates:
            board.grid[r][c] = val
            if self.backtrack_solve(board):
                return True
            # undo move and try next candidate
            board.grid[r][c] = EMPTY

        return False

    def is_solvable(self, board: SudokuBoard) -> bool:
        # validates user input using backtracking without modifying the original board
        if not board.is_valid_board():
            return False
        test_board = board.clone()
        return self.backtrack_solve(test_board)

    def count_solutions(self, board: SudokuBoard, limit: int = 2) -> int:
        # counts solutions up to `limit` (used by generator to check unique solution)
        if not board.is_valid_board():
            return 0
        test_board = board.clone()
        count = 0

        def _search() -> None:
            nonlocal count
            if count >= limit:
                return
            best = self._find_best_empty(test_board)
            if best is None:
                count += 1
                return
            r, c, candidates = best
            for val in candidates:
                test_board.grid[r][c] = val
                _search()
                test_board.grid[r][c] = EMPTY
                if count >= limit:
                    return

        _search()
        return count

    @staticmethod
    def format_ac3_tree(
        trace: List[Dict[str, object]], max_lines: int = 40
    ) -> str:
        # formats the AC-3 trace as an indented tree string (handy for the GUI & report)
        lines: List[str] = ["AC-3 Execution Tree:"]
        for entry in trace[:max_lines]:
            indent = "  " * int(entry.get("depth", 0))
            kind = entry["type"]
            if kind == "revise":
                xi, xj = entry["arc"]  # type: ignore[misc]
                removed = entry["removed"]
                rem = entry["remaining_domain"]
                lines.append(
                    f"{indent}|-- Revise({xi} -> {xj}): removed {removed}, domain={rem}"
                )
            elif kind == "branch":
                lines.append(
                    f"{indent}+-- Branch: try {entry['cell']} = {entry['guess']}"
                )
            elif kind == "wipeout":
                lines.append(
                    f"{indent}!== Domain wipeout at {entry['cell']} via {entry['trigger_arc']}"
                )

        if len(trace) > max_lines:
            lines.append(f"... ({len(trace) - max_lines} more AC-3 events omitted)")
        return "\n".join(lines)
