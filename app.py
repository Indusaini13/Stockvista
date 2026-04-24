from __future__ import annotations

import os
import sqlite3
import time
from dataclasses import dataclass
from functools import wraps
from typing import Any

import numpy as np
import pandas as pd
from flask import Flask, g, jsonify, redirect, render_template, request, session, url_for


app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "stockvista-demo-secret")

DEMO_USERNAME = "admin"
DEMO_PASSWORD = "1234"
ACTIVE_USERS = 1284
CACHE_TTL_SECONDS = 900
DEFAULT_SYMBOLS = [
    "RELIANCE.NS",
    "TCS.NS",
    "INFY.NS",
    "HDFCBANK.NS",
    "ICICIBANK.NS",
    "BHARTIARTL.NS",
    "LT.NS",
    "SBIN.NS",
    "ITC.NS",
    "HINDUNILVR.NS",
    "KOTAKBANK.NS",
    "AXISBANK.NS",
    "ASIANPAINT.NS",
    "MARUTI.NS",
    "SUNPHARMA.NS",
]
DEFAULT_HOLDINGS = {
    "RELIANCE.NS": 8,
    "TCS.NS": 5,
    "INFY.NS": 12,
    "HDFCBANK.NS": 9,
    "SBIN.NS": 20,
    "ITC.NS": 25,
}
DEFAULT_PORTFOLIO_QUANTITY = 1
DATABASE_PATH = os.path.join(app.root_path, "stockvista.db")
SEED_USERS = [
    ("admin", "1234", "admin@stockvista.local", "Market Analyst", "dark"),
    ("riya", "1234", "riya@stockvista.local", "Trader", "dark"),
    ("arjun", "1234", "arjun@stockvista.local", "Investor", "dark"),
]

_market_cache: dict[str, Any] = {"expires_at": 0.0, "payload": None}


@dataclass
class MarketPayload:
    stocks: list[dict[str, Any]]
    analysis: dict[str, Any]
    analytics: dict[str, Any]
    source: str
    updated_at: str
    error: str | None = None


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        connection = sqlite3.connect(DATABASE_PATH)
        connection.row_factory = sqlite3.Row
        g.db = connection
    return g.db


@app.teardown_appcontext
def close_db(exception: Exception | None) -> None:
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_database() -> None:
    connection = sqlite3.connect(DATABASE_PATH)
    cursor = connection.cursor()
    cursor.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            email TEXT NOT NULL,
            role TEXT NOT NULL,
            theme TEXT NOT NULL DEFAULT 'dark'
        );

        CREATE TABLE IF NOT EXISTS portfolio_holdings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            symbol TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            UNIQUE(user_id, symbol),
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS market_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            price REAL NOT NULL,
            previous_close REAL NOT NULL,
            growth_percent REAL NOT NULL,
            volume INTEGER NOT NULL,
            updated_at TEXT NOT NULL,
            source TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS analyzer_selections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            symbol TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(user_id, symbol),
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
        """
    )
    connection.commit()

    user_id = None
    for username, password, email, role, theme in SEED_USERS:
        cursor.execute(
            "INSERT OR IGNORE INTO users (username, password, email, role, theme) VALUES (?, ?, ?, ?, ?)",
            (username, password, email, role, theme),
        )

        if username == DEMO_USERNAME:
            row = cursor.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
            if row is not None:
                user_id = row[0]

    for symbol, quantity in DEFAULT_HOLDINGS.items():
        cursor.execute(
            "INSERT OR IGNORE INTO portfolio_holdings (user_id, symbol, quantity) VALUES (?, ?, ?)",
            (user_id, symbol, quantity),
        )

    cursor.execute("SELECT COUNT(*) FROM market_snapshots")
    snapshot_count = cursor.fetchone()[0]
    if snapshot_count == 0:
        seed_demo_market_data(cursor)

    connection.commit()
    connection.close()


def seed_demo_market_data(cursor: sqlite3.Cursor) -> None:
    rows = build_demo_market_rows(DEFAULT_SYMBOLS)
    timestamp = pd.Timestamp.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    for row in rows:
        cursor.execute(
            """
            INSERT OR REPLACE INTO market_snapshots
            (symbol, name, price, previous_close, growth_percent, volume, updated_at, source)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row["symbol"],
                row["name"],
                row["price"],
                row["previous_close"],
                row["growth_percent"],
                row["volume"],
                timestamp,
                "Demo SQL dataset",
            ),
        )


def login_required(view_func):
    @wraps(view_func)
    def wrapped_view(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("index"))
        return view_func(*args, **kwargs)

    return wrapped_view


@app.route("/")
def index():
    if session.get("logged_in"):
        return redirect(url_for("dashboard"))
    return render_template("login.html")


@app.route("/login", methods=["POST"])
def login():
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "").strip()

    connection = get_db()
    user = connection.execute(
        "SELECT id, username FROM users WHERE username = ? AND password = ?",
        (username, password),
    ).fetchone()

    if user:
        session["logged_in"] = True
        session["user_id"] = user["id"]
        session["username"] = user["username"]
        return redirect(url_for("dashboard"))

    return render_template("login.html", error="Invalid username or password.")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")

    username = request.form.get("username", "").strip()
    password = request.form.get("password", "").strip()
    confirm_password = request.form.get("confirm_password", "").strip()
    email = request.form.get("email", "").strip() or f"{username}@stockvista.local"
    role = request.form.get("role", "Investor").strip() or "Investor"

    if not username or not password:
        return render_template("register.html", register_error="User ID and password are required.")

    if password != confirm_password:
        return render_template("register.html", register_error="Password and confirm password must match.")

    connection = get_db()
    existing_user = connection.execute(
        "SELECT id FROM users WHERE username = ? OR email = ?",
        (username, email),
    ).fetchone()
    if existing_user:
        return render_template("register.html", register_error="That user ID already exists.")

    cursor = connection.execute(
        "INSERT INTO users (username, password, email, role, theme) VALUES (?, ?, ?, ?, ?)",
        (username, password, email, role, "dark"),
    )
    connection.commit()
    ensure_user_holdings(connection, cursor.lastrowid)
    connection.commit()

    session["logged_in"] = True
    session["user_id"] = cursor.lastrowid
    session["username"] = username
    return redirect(url_for("dashboard"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/dashboard")
@login_required
def dashboard():
    market = get_market_payload()
    saved_symbols = get_saved_analyzer_symbols(session.get("user_id"))
    stock_map = {stock["symbol"]: stock for stock in market.stocks}
    saved_stocks = [stock_map[symbol] for symbol in saved_symbols if symbol in stock_map]
    saved_analysis = build_live_analysis(saved_stocks)
    summary = market.analysis | {
        "active_users": ACTIVE_USERS,
        "source": market.source,
        "updated_at": market.updated_at,
        "error": market.error,
    }
    return render_template(
        "dashboard.html",
        summary=summary,
        stocks=market.stocks,
        selected_symbols=saved_symbols,
        saved_analysis=saved_analysis,
        current_page="dashboard",
        username=session.get("username", DEMO_USERNAME),
    )


@app.route("/analytics")
@login_required
def analytics():
    market = get_market_payload()
    return render_template(
        "analytics.html",
        analytics=market.analytics,
        source=market.source,
        updated_at=market.updated_at,
        error=market.error,
        current_page="analytics",
    )


@app.route("/portfolio")
@login_required
def portfolio():
    market = get_market_payload()
    ensure_user_holdings(get_db(), session.get("user_id"))
    portfolio_data = build_portfolio_data(market.stocks)
    return render_template(
        "portfolio.html",
        portfolio=portfolio_data,
        source=market.source,
        updated_at=market.updated_at,
        error=market.error,
        current_page="portfolio",
    )


@app.route("/settings")
@login_required
def settings():
    profile = get_user_profile(session.get("user_id"))
    return render_template("settings.html", profile=profile, current_page="settings")


@app.route("/api/live-analyzer", methods=["POST"])
@login_required
def live_analyzer():
    payload = request.get_json(silent=True) or {}
    selected_symbols = payload.get("symbols", [])
    persist_selection(session.get("user_id"), selected_symbols)

    market = get_market_payload()
    stock_map = {stock["symbol"]: stock for stock in market.stocks}
    selected_stocks = [stock_map[symbol] for symbol in selected_symbols if symbol in stock_map]

    return jsonify(build_live_analysis(selected_stocks))


def get_market_payload() -> MarketPayload:
    now = time.time()
    if _market_cache["payload"] and _market_cache["expires_at"] > now:
        return _market_cache["payload"]

    payload = load_market_payload_from_sql()
    _market_cache["payload"] = payload
    _market_cache["expires_at"] = now + CACHE_TTL_SECONDS
    return payload


def load_market_payload_from_sql() -> MarketPayload:
    connection = get_db()
    rows = connection.execute(
        "SELECT symbol, name, price, previous_close, growth_percent, volume, updated_at, source FROM market_snapshots ORDER BY id"
    ).fetchall()

    if not rows:
        cursor = connection.cursor()
        seed_demo_market_data(cursor)
        connection.commit()
        rows = connection.execute(
            "SELECT symbol, name, price, previous_close, growth_percent, volume, updated_at, source FROM market_snapshots ORDER BY id"
        ).fetchall()

    stocks = [
        {
            "symbol": row["symbol"],
            "name": row["name"],
            "price": round(float(row["price"]), 2),
            "previous_close": round(float(row["previous_close"]), 2),
            "growth_percent": round(float(row["growth_percent"]), 2),
            "market_value": round(float(row["price"]) * 100, 2),
            "volume": int(row["volume"]),
            "signal": "BUY" if row["growth_percent"] > 0 else "SELL" if row["growth_percent"] < 0 else "HOLD",
        }
        for row in rows
    ]

    analysis = analyze_stocks(stocks)
    analytics_payload = build_analytics_payload_from_stocks(stocks)
    updated_at = rows[0]["updated_at"] if rows else pd.Timestamp.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    source = rows[0]["source"] if rows else "Demo SQL dataset"

    return MarketPayload(
        stocks=stocks,
        analysis=analysis,
        analytics=analytics_payload,
        source=source,
        updated_at=updated_at,
        error=None,
    )


def get_user_profile(user_id: int | None) -> dict[str, Any]:
    connection = get_db()
    if user_id is None:
        return {
            "username": DEMO_USERNAME,
            "email": "admin@stockvista.local",
            "role": "Market Analyst",
            "theme": "dark",
        }

    row = connection.execute(
        "SELECT username, email, role, theme FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()

    if row is None:
        return {
            "username": DEMO_USERNAME,
            "email": "admin@stockvista.local",
            "role": "Market Analyst",
            "theme": "dark",
        }

    return dict(row)


def ensure_user_holdings(connection: sqlite3.Connection, user_id: int | None) -> None:
    if user_id is None:
        return

    existing_row = connection.execute(
        "SELECT 1 FROM portfolio_holdings WHERE user_id = ? LIMIT 1",
        (user_id,),
    ).fetchone()
    if existing_row is not None:
        return

    for symbol in DEFAULT_SYMBOLS:
        quantity = DEFAULT_HOLDINGS.get(symbol, DEFAULT_PORTFOLIO_QUANTITY)
        connection.execute(
            "INSERT OR IGNORE INTO portfolio_holdings (user_id, symbol, quantity) VALUES (?, ?, ?)",
            (user_id, symbol, quantity),
        )
    connection.commit()


def get_saved_analyzer_symbols(user_id: int | None) -> list[str]:
    if user_id is None:
        return []

    connection = get_db()
    rows = connection.execute(
        "SELECT symbol FROM analyzer_selections WHERE user_id = ? ORDER BY id",
        (user_id,),
    ).fetchall()
    return [row["symbol"] for row in rows]


def persist_selection(user_id: int | None, symbols: list[str]) -> None:
    if user_id is None:
        return

    connection = get_db()
    connection.execute("DELETE FROM analyzer_selections WHERE user_id = ?", (user_id,))
    timestamp = pd.Timestamp.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    unique_symbols = list(dict.fromkeys(symbols))
    for symbol in unique_symbols:
        connection.execute(
            "INSERT INTO analyzer_selections (user_id, symbol, created_at) VALUES (?, ?, ?)",
            (user_id, symbol, timestamp),
        )
    connection.commit()


def analyze_stocks(stocks: list[dict[str, Any]]) -> dict[str, Any]:
    frame = pd.DataFrame(stocks)
    if frame.empty:
        return {
            "total_stocks": 0,
            "market_value": 0.0,
            "average_price": 0.0,
            "growth_percent": 0.0,
            "highest_stock": None,
            "lowest_stock": None,
            "best_performing_stock": None,
            "top_stock": "N/A",
        }

    highest_row = frame.loc[frame["price"].idxmax()].to_dict()
    lowest_row = frame.loc[frame["price"].idxmin()].to_dict()
    best_row = frame.loc[frame["growth_percent"].idxmax()].to_dict()
    return {
        "total_stocks": int(len(frame)),
        "market_value": round(float(frame["market_value"].sum()), 2),
        "average_price": round(float(frame["price"].mean()), 2),
        "growth_percent": round(float(frame["growth_percent"].mean()), 2),
        "highest_stock": highest_row,
        "lowest_stock": lowest_row,
        "best_performing_stock": best_row,
        "top_stock": best_row["name"],
    }


def build_live_analysis(stocks: list[dict[str, Any]]) -> dict[str, Any]:
    if not stocks:
        return {
            "selected_count": 0,
            "investment": 0.0,
            "total_revenue": 0.0,
            "profit_loss": 0.0,
            "average_growth": 0.0,
            "profit_loss_label": "No stocks selected",
            "top_pick": None,
            "records": [],
        }

    investment = sum(stock["previous_close"] for stock in stocks)
    total_revenue = sum(stock["price"] for stock in stocks)
    profit_loss = total_revenue - investment
    top_pick = max(stocks, key=lambda stock: stock["growth_percent"])

    return {
        "selected_count": len(stocks),
        "investment": round(investment, 2),
        "total_revenue": round(total_revenue, 2),
        "profit_loss": round(profit_loss, 2),
        "average_growth": round(sum(stock["growth_percent"] for stock in stocks) / len(stocks), 2),
        "profit_loss_label": "Profit" if profit_loss >= 0 else "Loss",
        "top_pick": {
            "name": top_pick["name"],
            "symbol": top_pick["symbol"],
            "growth_percent": top_pick["growth_percent"],
            "signal": top_pick["signal"],
        },
        "records": [
            {
                "name": stock["name"],
                "symbol": stock["symbol"],
                "price": stock["price"],
                "previous_close": stock["previous_close"],
                "profit_loss": round(stock["price"] - stock["previous_close"], 2),
                "growth_percent": stock["growth_percent"],
                "signal": stock["signal"],
            }
            for stock in stocks
        ],
    }


def build_analytics_payload_from_stocks(stocks: list[dict[str, Any]]) -> dict[str, Any]:
    sorted_stocks = sorted(stocks, key=lambda item: item["growth_percent"], reverse=True)
    history_labels = [f"Day {index}" for index in range(1, 11)]
    seed_price = stocks[0]["price"] if stocks else 0
    time_series_values = [round(seed_price * (0.94 + index * 0.015), 2) for index in range(10)]
    return {
        "comparison_labels": [stock["name"] for stock in stocks],
        "comparison_prices": [stock["price"] for stock in stocks],
        "growth_values": [stock["growth_percent"] for stock in stocks],
        "time_series_labels": history_labels,
        "time_series_values": time_series_values,
        "top_gainers": sorted_stocks[:3],
        "top_losers": sorted(sorted_stocks[-3:], key=lambda item: item["growth_percent"]),
    }


def build_portfolio_data(stocks: list[dict[str, Any]]) -> dict[str, Any]:
    connection = get_db()
    ensure_user_holdings(connection, session.get("user_id"))
    rows = connection.execute(
        "SELECT symbol, quantity FROM portfolio_holdings WHERE user_id = ? ORDER BY symbol",
        (session.get("user_id"),),
    ).fetchall()

    quantity_map = {row["symbol"]: row["quantity"] for row in rows}
    holdings = []
    total_value = 0.0
    total_cost = 0.0

    for stock in stocks:
        quantity = quantity_map.get(stock["symbol"])
        if not quantity:
            continue

        invested_price = stock["previous_close"] * quantity
        current_value = stock["price"] * quantity
        profit_loss = current_value - invested_price
        total_value += current_value
        total_cost += invested_price
        holdings.append(
            {
                "symbol": stock["symbol"],
                "name": stock["name"],
                "quantity": quantity,
                "price": stock["price"],
                "current_value": round(current_value, 2),
                "profit_loss": round(profit_loss, 2),
            }
        )

    return {
        "holdings": holdings,
        "total_value": round(total_value, 2),
        "profit_loss": round(total_value - total_cost, 2),
        "pie_labels": [row["name"] for row in holdings],
        "pie_values": [row["current_value"] for row in holdings],
    }


def build_demo_market_rows(symbols: list[str]) -> list[dict[str, Any]]:
    base_prices = np.array([2940, 4050, 1495, 1680, 1125, 1422, 3650, 820, 455, 2380, 1765, 1180, 2875, 12640, 1685], dtype=float)
    rows = []
    for index, symbol in enumerate(symbols):
        drift = np.linspace(-2, 2, 30) + (index * 0.15)
        seasonal = np.sin(np.linspace(0, 3.14, 30)) * (index + 1) * 1.1
        closes = base_prices[index % len(base_prices)] + drift * 12 + seasonal * 7
        latest_price = round(float(closes[-1]), 2)
        previous_close = round(float(closes[-2]), 2)
        growth_percent = round(((latest_price - previous_close) / previous_close) * 100, 2) if previous_close else 0.0
        rows.append(
            {
                "symbol": symbol,
                "name": symbol,
                "price": latest_price,
                "previous_close": previous_close,
                "growth_percent": growth_percent,
                "volume": int(100000 + index * 5000 + 29 * 850),
            }
        )
    return rows


init_database()


if __name__ == "__main__":
    app.run(debug=True)

