const gridEl = document.getElementById("sudoku-grid");
const statusBanner = document.getElementById("status-banner");
const ac3LogEl = document.getElementById("ac3-log");

const difficultySelect = document.getElementById("difficulty-select");
const difficultyGroup = document.getElementById("difficulty-group");
const mode2Group = document.getElementById("mode2-group");

const btnNewGame = document.getElementById("btn-new-game");
const btnClearBoard = document.getElementById("btn-clear-board");
const btnValidateLoad = document.getElementById("btn-validate-load");
const btnSolve = document.getElementById("btn-solve");
const btnUndo = document.getElementById("btn-undo");
const btnExportLog = document.getElementById("btn-export-log");
const btnBenchmark = document.getElementById("btn-benchmark");
const btnCloseBench = document.getElementById("btn-close-bench");

const speedSlider = document.getElementById("speed-slider");
const speedLabel = document.getElementById("speed-label");

const statTime = document.getElementById("stat-time");
const statRevisions = document.getElementById("stat-revisions");
const statBt = document.getElementById("stat-bt");

const benchmarkCard = document.getElementById("benchmark-card");
const benchBody = document.getElementById("bench-body");

let currentMode = "mode1"; // mode1 | mode2 | bonus
let isAnimating = false;
let lastTrace = [];
let cells = [];

function setStatus(message, type = "info") {
    statusBanner.textContent = message;
    statusBanner.className = `status-banner ${type}`;
}

function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
}

// Build the 9x9 grid inputs once
function initGrid() {
    gridEl.innerHTML = "";
    cells = Array.from({ length: 9 }, () => Array(9).fill(null));

    for (let r = 0; r < 9; r++) {
        for (let c = 0; c < 9; c++) {
            const input = document.createElement("input");
            input.type = "text";
            input.inputMode = "numeric";
            input.maxLength = 1;
            input.className = "cell";
            input.dataset.row = r;
            input.dataset.col = c;

            input.addEventListener("input", (e) => handleCellInput(r, c, e));
            gridEl.appendChild(input);
            cells[r][c] = input;
        }
    }
}

function renderBoard(grid, fixed) {
    for (let r = 0; r < 9; r++) {
        for (let c = 0; c < 9; c++) {
            const cell = cells[r][c];
            const val = grid[r][c];
            const isFixed = fixed ? fixed[r][c] : false;

            cell.value = val === 0 ? "" : String(val);
            cell.className = "cell";

            if (currentMode === "mode2") {
                cell.readOnly = false;
                if (val !== 0) cell.classList.add("user-val");
            } else if (currentMode === "mode1") {
                cell.readOnly = true;
                if (isFixed) cell.classList.add("fixed");
            } else if (currentMode === "bonus") {
                cell.readOnly = isFixed;
                if (isFixed) {
                    cell.classList.add("fixed");
                } else if (val !== 0) {
                    cell.classList.add("user-val");
                }
            }
        }
    }
}

function readGridFromUI() {
    return cells.map((row) =>
        row.map((cell) => {
            const n = parseInt(cell.value, 10);
            return n >= 1 && n <= 9 ? n : 0;
        })
    );
}

function clearConflicts() {
    for (let r = 0; r < 9; r++) {
        for (let c = 0; c < 9; c++) {
            cells[r][c].classList.remove("conflict");
        }
    }
}

async function handleCellInput(r, c, e) {
    if (isAnimating) return;

    const raw = e.target.value.replace(/[^1-9]/g, "");
    e.target.value = raw;
    const val = raw === "" ? 0 : parseInt(raw, 10);

    if (currentMode === "mode2") {
        e.target.classList.toggle("user-val", val !== 0);
        return;
    }

    if (currentMode === "bonus") {
        clearConflicts();
        const res = await fetch("/api/move", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ row: r, col: c, val, check_solvability: true }),
        });
        const data = await res.json();

        if (!data.accepted) {
            e.target.value = "";
            e.target.classList.add("conflict");
            if (data.conflicts) {
                data.conflicts.forEach(([cr, cc]) => cells[cr][cc].classList.add("conflict"));
            }
            setStatus(data.reason, "error");
            return;
        }

        renderBoard(data.board.grid, data.board.fixed);
        if (data.is_solved) {
            setStatus("Congratulations! You solved the Sudoku board!", "success");
        } else if (data.solvable === false) {
            setStatus("Valid move locally, but this leads to an unsolvable board. Try Undo!", "warning");
        } else {
            setStatus("Valid move! Keep going.", "info");
        }
    }
}

async function startNewGame() {
    if (isAnimating) return;
    const difficulty = difficultySelect.value;
    setStatus(`Generating ${difficulty} puzzle...`, "info");

    const res = await fetch("/api/new-game", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ difficulty }),
    });
    const data = await res.json();

    renderBoard(data.board.grid, data.board.fixed);
    resetLogAndStats();
    setStatus(`Loaded new ${difficulty} puzzle.`, "success");
}

async function validateAndLoadCustomBoard() {
    if (isAnimating) return;
    const grid = readGridFromUI();
    setStatus("Validating board with Backtracking...", "info");

    const res = await fetch("/api/load-board", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ grid }),
    });
    const data = await res.json();

    if (!data.valid || !data.solvable) {
        setStatus(data.error || "Invalid or unsolvable board.", "error");
        return false;
    }

    renderBoard(data.board.grid, data.board.fixed);
    setStatus("Board is valid and solvable! Click 'Solve with AI' to watch AC-3.", "success");
    return true;
}

async function solveWithAI() {
    if (isAnimating) return;

    if (currentMode === "mode2") {
        const ok = await validateAndLoadCustomBoard();
        if (!ok) return;
    }

    isAnimating = true;
    toggleControls(true);
    setStatus("Running AC-3 & MAC Backtracking...", "info");

    const res = await fetch("/api/solve", { method: "POST" });
    const data = await res.json();

    lastTrace = data.ac3_trace || [];
    renderAC3Log(lastTrace);

    const revCount = lastTrace.filter((e) => e.type === "revise").length;
    statTime.textContent = `${data.solve_time_ms} ms`;
    statRevisions.textContent = revCount;
    statBt.textContent = data.used_backtracking ? "Yes (MAC)" : "No (Pure AC-3)";
    btnExportLog.disabled = lastTrace.length === 0;

    if (!data.solved) {
        setStatus(data.error || "Could not solve board.", "error");
        isAnimating = false;
        toggleControls(false);
        return;
    }

    // Animate solve steps smoothly
    const delay = parseInt(speedSlider.value, 10);
    for (const step of data.solve_steps) {
        const cell = cells[step.row][step.col];
        if (step.val === 0) {
            cell.value = "";
            cell.classList.remove("ai-ac3", "ai-guess");
        } else {
            cell.value = String(step.val);
            cell.classList.remove("ai-ac3", "ai-guess");
            cell.classList.add(step.source === "backtrack_guess" ? "ai-guess" : "ai-ac3");
        }
        if (delay > 0) await sleep(delay);
    }

    // Ensure final solved matrix is synced
    for (let r = 0; r < 9; r++) {
        for (let c = 0; c < 9; c++) {
            cells[r][c].value = String(data.board[r][c]);
        }
    }

    setStatus(`Solved in ${data.solve_time_ms} ms (${revCount} AC-3 revisions).`, "success");
    isAnimating = false;
    toggleControls(false);
}

function formatArcs(arcs) {
    if (!arcs || !arcs.length) return "None";
    return arcs.map(([a, b]) => `((${a})→(${b}))`).join(", ");
}

function renderAC3Log(trace) {
    if (!trace || trace.length === 0) {
        ac3LogEl.innerHTML = `<div class="log-placeholder">No AC-3 revisions recorded.</div>`;
        return;
    }

    const fragment = document.createDocumentFragment();
    const maxDisplay = 350;

    trace.slice(0, maxDisplay).forEach((entry, idx) => {
        const div = document.createElement("div");
        div.className = `log-entry ${entry.type}`;
        const indent = "&nbsp;".repeat((entry.depth || 0) * 3);

        if (entry.type === "revise") {
            const [xi, xj] = entry.arc;
            const addedCount = entry.added_arcs ? entry.added_arcs.length : 0;
            div.innerHTML =
                `${indent}<span class="badge revise">REVISE</span> #${idx + 1} Arc ((${xi}) → (${xj})) | ` +
                `Removed: [${entry.removed.join(", ")}] | New Domain: [${entry.remaining_domain.join(", ")}]` +
                `<div style="color:#94a3b8;font-size:0.74rem;margin-top:2px;">` +
                `${indent}↳ Added ${addedCount} Arcs: ${formatArcs(entry.added_arcs)}</div>`;
        } else if (entry.type === "branch") {
            div.innerHTML = `${indent}<span class="badge branch">BRANCH</span> Guess (${entry.cell}) = ${entry.guess}`;
        } else if (entry.type === "wipeout") {
            div.innerHTML = `${indent}<span class="badge wipeout">WIPEOUT</span> Empty domain at (${entry.cell}) via (${entry.trigger_arc[0]}) → (${entry.trigger_arc[1]})`;
        }
        fragment.appendChild(div);
    });

    if (trace.length > maxDisplay) {
        const more = document.createElement("div");
        more.className = "log-placeholder";
        more.textContent = `... ${trace.length - maxDisplay} more entries (click Export .txt to download full log).`;
        fragment.appendChild(more);
    }

    ac3LogEl.innerHTML = "";
    ac3LogEl.appendChild(fragment);
}

function exportLogTxt() {
    if (!lastTrace.length) return;
    const lines = lastTrace.map((e, i) => {
        const indent = "  ".repeat(e.depth || 0);
        if (e.type === "revise") {
            const added = e.added_arcs
                ? e.added_arcs.map(([a, b]) => `((${a})->(${b}))`).join(", ")
                : "None";
            return (
                `${indent}[#${i + 1}] REVISE Arc (${e.arc[0]}) -> (${e.arc[1]}) | ` +
                `Removed: [${e.removed.join(", ")}] | New Domain: [${e.remaining_domain.join(", ")}]\n` +
                `${indent}    Added Arcs (${e.added_arcs ? e.added_arcs.length : 0}): ${added}`
            );
        }
        if (e.type === "branch") {
            return `${indent}[#${i + 1}] BRANCH Guess (${e.cell}) = ${e.guess}`;
        }
        return `${indent}[#${i + 1}] WIPEOUT Cell (${e.cell}) via (${e.trigger_arc[0]}) -> (${e.trigger_arc[1]})`;
    });

    const blob = new Blob([lines.join("\n")], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "ac3_execution_log.txt";
    a.click();
    URL.revokeObjectURL(url);
}

async function runBenchmark() {
    if (isAnimating) return;
    setStatus("Running benchmark (Easy, Intermediate, Hard)...", "info");
    btnBenchmark.disabled = true;

    const res = await fetch("/api/benchmark?runs=3");
    const data = await res.json();

    benchBody.innerHTML = "";
    for (const [level, stats] of Object.entries(data)) {
        const tr = document.createElement("tr");
        tr.innerHTML = `
            <td style="text-transform:capitalize;font-weight:600">${level}</td>
            <td>${stats.avg_time_ms} ms</td>
            <td>${stats.avg_ac3_revisions}</td>
            <td>${stats.used_backtracking_runs} / ${stats.runs}</td>
        `;
        benchBody.appendChild(tr);
    }

    benchmarkCard.classList.remove("hidden");
    btnBenchmark.disabled = false;
    setStatus("Benchmark complete! Ready for your report.", "success");
}

function resetLogAndStats() {
    lastTrace = [];
    statTime.textContent = "--";
    statRevisions.textContent = "--";
    statBt.textContent = "--";
    btnExportLog.disabled = true;
    ac3LogEl.innerHTML = `<div class="log-placeholder">Run the AI solver to inspect every AC-3 revision, domain reduction, and backtrack branch.</div>`;
}

function toggleControls(disabled) {
    btnNewGame.disabled = disabled;
    btnSolve.disabled = disabled;
    btnValidateLoad.disabled = disabled;
    btnClearBoard.disabled = disabled;
    btnUndo.disabled = disabled;
}

// Mode Switcher
document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
        if (isAnimating) return;
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        currentMode = btn.dataset.mode;

        difficultyGroup.classList.toggle("hidden", currentMode === "mode2");
        mode2Group.classList.toggle("hidden", currentMode !== "mode2");
        btnUndo.classList.toggle("hidden", currentMode !== "bonus");

        clearConflicts();
        resetLogAndStats();

        if (currentMode === "mode2") {
            const empty = Array.from({ length: 9 }, () => Array(9).fill(0));
            renderBoard(empty, null);
            setStatus("Mode 2: Enter your custom Sudoku numbers, then click Validate & Load.", "info");
        } else {
            startNewGame();
        }
    });
});

// Event Listeners
btnNewGame.addEventListener("click", startNewGame);
btnSolve.addEventListener("click", solveWithAI);
btnValidateLoad.addEventListener("click", validateAndLoadCustomBoard);
btnClearBoard.addEventListener("click", () => {
    const empty = Array.from({ length: 9 }, () => Array(9).fill(0));
    renderBoard(empty, null);
    setStatus("Board cleared.", "info");
});

btnUndo.addEventListener("click", async () => {
    const res = await fetch("/api/undo", { method: "POST" });
    const data = await res.json();
    if (data.undone) {
        renderBoard(data.board.grid, data.board.fixed);
        setStatus("Last move undone.", "info");
    }
});

speedSlider.addEventListener("input", () => {
    speedLabel.textContent = `${speedSlider.value} ms`;
});

btnExportLog.addEventListener("click", exportLogTxt);
btnBenchmark.addEventListener("click", runBenchmark);
btnCloseBench.addEventListener("click", () => benchmarkCard.classList.add("hidden"));

// Boot
initGrid();
startNewGame();