"""
FastAPI Web Server and REST API for the Sudoku CSP Solver.

Exposes clean HTTP endpoints connecting the HTML/CSS/JS frontend to
SudokuBackend for Mode 1 (generated puzzle), Mode 2 (custom user board),
Bonus (interactive constraint-checked play), and difficulty benchmarking.
"""

from typing import List, Optional
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from puzzle_generator import SudokuBackend


app = FastAPI(title="Sudoku CSP Solver")

# allow cross-origin requests so the frontend can talk to the API smoothly
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# unified backend controller holding the active board, solver, and generator
backend = SudokuBackend()


# --- Request Schemas (Pydantic Validation) ---


class NewGameRequest(BaseModel):
    # difficulty must be one of: easy, intermediate, or hard
    difficulty: str = "intermediate"
    seed: Optional[int] = None


class LoadBoardRequest(BaseModel):
    # expects a 9x9 matrix of ints where 0 represents an empty cell
    grid: List[List[int]]


class MoveRequest(BaseModel):
    # payload for placing or clearing (val=0) a cell in interactive bonus mode
    row: int
    col: int
    val: int
    check_solvability: bool = True


# --- Mode 1: Generate Random Puzzle & Let AI Solve It ---


@app.post("/api/new-game")
def new_game(req: NewGameRequest):
    # generates a fresh solvable puzzle for the requested difficulty
    return backend.new_random_game(difficulty=req.difficulty, seed=req.seed)


@app.post("/api/solve")
def solve_board():
    # runs AC-3 (+ MAC backtracking if needed) and returns solve steps & AC-3 trace
    return backend.solve_current_board()


# --- Mode 2: User Inputs Custom Board -> Validate -> AI Solves ---


@app.post("/api/load-board")
def load_board(req: LoadBoardRequest):
    # validates constraints and checks solvability via Backtracking before loading
    return backend.load_user_board(req.grid)


# --- Bonus: Interactive Mode (Live Constraint Checking & Undo) ---


@app.post("/api/move")
def make_move(req: MoveRequest):
    # checks row/col/box conflicts for a single user entry and reports if still solvable
    return backend.place_user_number(
        row=req.row,
        col=req.col,
        val=req.val,
        check_solvability=req.check_solvability,
    )


@app.post("/api/undo")
def undo_move():
    # reverts the last interactive move in O(1) using the board's move_history stack
    undone = backend.board.undo_move()
    return {
        "undone": undone is not None,
        "board": backend.board.to_dict(),
    }


# --- Report Helper: Compare Easy vs Intermediate vs Hard ---


@app.get("/api/benchmark")
def benchmark(runs: int = 3):
    # collects average solve times and AC-3 stats across difficulties for the report
    return backend.benchmark_difficulties(runs_per_level=runs)


# --- Frontend Static Files ---

## mounting static/ here avoids running two separate servers (backend + frontend)
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def serve_frontend():
    # serves the main HTML page when opening http://127.0.0.1:8000/
    return FileResponse("static/index.html")