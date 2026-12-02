"""
Flask web interface for the switch matrix tester.

Provides game selection and four test modes (list, snapshot, diode, monitor)
as simple mobile-friendly pages. Walk test, pin continuity, and remap are
CLI-only -- they require interactive back-and-forth that doesn't suit a page.
"""

import glob
import json
import os
import threading
import time

from flask import Flask, Response, redirect, render_template, stream_with_context, url_for

from .tester import diode_scan, load_game, scan_matrix, setup_gpio

app = Flask(__name__)

_game: dict | None = None
_game_slug: str | None = None
_gpio_lock = threading.Lock()
_games_dir = "games"


def _games_list(platform=None):
    """(slug, name) for each game file, optionally only those for one platform."""
    result = []
    for path in sorted(glob.glob(os.path.join(_games_dir, "*.json"))):
        slug = os.path.splitext(os.path.basename(path))[0]
        try:
            with open(path) as f:
                data = json.load(f)
            name = data.get("game", slug)
            game_platform = data.get("platform", "")
        except (OSError, json.JSONDecodeError):
            name, game_platform = slug, ""
        if platform is None or game_platform == platform:
            result.append((slug, name))
    return result


def _platforms_dir():
    # Same location load_game() resolves: <games_dir>/../platforms
    return os.path.normpath(os.path.join(_games_dir, "..", "platforms"))


def _platforms_list():
    """(slug, name, description, game_count) for each platform file."""
    result = []
    for path in sorted(glob.glob(os.path.join(_platforms_dir(), "*.json"))):
        slug = os.path.splitext(os.path.basename(path))[0]
        try:
            with open(path) as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            data = {}
        result.append((
            slug,
            data.get("name", slug),
            data.get("description", ""),
            len(_games_list(slug)),
        ))
    return sorted(result, key=lambda b: b[1].lower())


def _load_game_if_needed(slug: str) -> dict:
    global _game, _game_slug
    if _game_slug != slug:
        path = os.path.join(_games_dir, f"{slug}.json")
        _game = load_game(path)
        setup_gpio(_game)
        _game_slug = slug
    assert _game is not None
    return _game


@app.route("/")
def index():
    return render_template("index.html", boards=_platforms_list())


@app.route("/board/<platform>")
def board_games(platform):
    boards = {slug: name for slug, name, _desc, _n in _platforms_list()}
    if platform not in boards:
        return render_template("index.html", boards=_platforms_list()), 404
    return render_template(
        "board.html",
        platform=platform,
        board_name=boards[platform],
        games=_games_list(platform),
    )


@app.errorhandler(404)
def captive_redirect(_err):
    # Captive portal: OS connectivity probes (Android /generate_204, iOS
    # /hotspot-detect.html, Windows /connecttest.txt, ...) arrive here via
    # DNS hijack + DNAT. Any non-success reply makes the OS show its sign-in
    # sheet; redirecting lands that sheet on the game list.
    return redirect(url_for("index"), code=302)


@app.route("/game/<slug>")
def game_dashboard(slug):
    with _gpio_lock:
        game = _load_game_if_needed(slug)
    return render_template("game.html", game=game, slug=slug)


@app.route("/game/<slug>/list")
def switch_list(slug):
    with _gpio_lock:
        game = _load_game_if_needed(slug)
    switches = sorted(
        [
            {
                "num": sw_num,
                "name": name,
                "strobe": game["strobe_wires"].get(col, "?"),
                "ret": game["return_wires"].get(row, "?"),
            }
            for (col, row), (sw_num, name) in game["switch_map"].items()
        ],
        key=lambda s: s["num"],
    )
    return render_template("list.html", game=game, slug=slug, switches=switches)


@app.route("/game/<slug>/snapshot")
def snapshot(slug):
    with _gpio_lock:
        game = _load_game_if_needed(slug)
        closed = scan_matrix(game)
    def _label(labels, i):
        return labels[i] if i < len(labels) else ""

    strobes = [
        {"num": f"ST{c}", "conn": _label(game.get("strobe_labels", []), c)}
        for c in range(game["num_cols"])
    ]
    grid = []
    for r in range(game["num_rows"]):
        row_cells = []
        for c in range(game["num_cols"]):
            sw_num, name = game["switch_map"].get((c, r), (0, "?"))
            row_cells.append({"num": sw_num, "name": name, "closed": (c, r) in closed})
        grid.append({
            "num": f"I{r}",
            "conn": _label(game.get("return_labels", []), r),
            "cells": row_cells,
        })
    return render_template("snapshot.html", game=game, slug=slug, grid=grid, strobes=strobes)


@app.route("/game/<slug>/diode")
def diode(slug):
    with _gpio_lock:
        game = _load_game_if_needed(slug)
        shorted = diode_scan(game)
    results = []
    for col, row in shorted:
        sw_num, name = game["switch_map"].get((col, row), (0, "?"))
        results.append({
            "num": sw_num,
            "name": name,
            "strobe": game["strobe_wires"].get(col, "?"),
            "ret": game["return_wires"].get(row, "?"),
        })
    return render_template("diode.html", game=game, slug=slug, results=results)


@app.route("/game/<slug>/monitor")
def monitor(slug):
    with _gpio_lock:
        game = _load_game_if_needed(slug)
    stream_url = url_for("monitor_stream", slug=slug)
    return render_template("monitor.html", game=game, slug=slug, stream_url=stream_url)


@app.route("/game/<slug>/monitor/stream")
def monitor_stream(slug):
    with _gpio_lock:
        game = _load_game_if_needed(slug)

    def generate():
        prev = set()
        while True:
            with _gpio_lock:
                current = scan_matrix(game)
            for pos in current - prev:
                col, row = pos
                sw_num, name = game["switch_map"].get(pos, (0, "?"))
                yield "data: " + json.dumps({
                    "event": "closed", "num": sw_num, "name": name,
                    "col": col, "row": row,
                }) + "\n\n"
            for pos in prev - current:
                col, row = pos
                sw_num, name = game["switch_map"].get(pos, (0, "?"))
                yield "data: " + json.dumps({
                    "event": "opened", "num": sw_num, "name": name,
                    "col": col, "row": row,
                }) + "\n\n"
            prev = current
            time.sleep(0.02)

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def main():
    global _games_dir
    import argparse

    parser = argparse.ArgumentParser(description="Switch tester web interface")
    parser.add_argument(
        "--games-dir", default="games",
        help="Directory containing game JSON files (default: games)",
    )
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=5000)
    args = parser.parse_args()
    _games_dir = args.games_dir
    print(f"Switch tester web UI -- http://0.0.0.0:{args.port}")
    app.run(host=args.host, port=args.port, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
