"""Flask バックエンド — Claude AI 株式投資シミュレーター"""

import json
import os
from datetime import datetime, timedelta

from flask import Flask, jsonify, render_template, request
from data_generator import PriceSimulator, STOCK_PARAMS, HISTORY_DAYS, get_trading_dates
from trading_engine import TradingEngine

app       = Flask(__name__)
engine    = TradingEngine()
simulator = PriceSimulator(seed=2026)   # 再現性のため固定シード

PORTFOLIO_FILE  = 'portfolio.json'
INITIAL_CAPITAL = 100_000   # ¥100,000


# ──────────────────────────────────────────────
# ポートフォリオの永続化
# ──────────────────────────────────────────────

def load_portfolio() -> dict:
    if os.path.exists(PORTFOLIO_FILE):
        with open(PORTFOLIO_FILE, encoding='utf-8') as f:
            return json.load(f)
    return _create_new_portfolio()


def save_portfolio(portfolio: dict) -> None:
    with open(PORTFOLIO_FILE, 'w', encoding='utf-8') as f:
        json.dump(portfolio, f, ensure_ascii=False, indent=2, default=str)


def _create_new_portfolio() -> dict:
    """新規ポートフォリオを作成（初期履歴を生成）"""
    # GBM で 90 日分の初期価格履歴を生成
    price_history = simulator.generate_initial_history()

    # チャート用の日付ラベルを生成（90日分の取引日）
    dates = get_trading_dates(start_offset_days=HISTORY_DAYS, n_days=HISTORY_DAYS + 1)

    chart_dates: dict[str, list[str]] = {}
    for ticker in STOCK_PARAMS:
        chart_dates[ticker] = dates[:]

    portfolio = {
        'cash':           INITIAL_CAPITAL,
        'holdings':       {},
        'trade_history':  [],
        'simulation_log': [],
        'price_history':  price_history,
        'chart_dates':    chart_dates,
        'sim_day':        HISTORY_DAYS,
        'virtual_date':   dates[-1],
        'started_at':     datetime.now().isoformat(),
    }
    save_portfolio(portfolio)
    return portfolio


def _next_virtual_date(current: str) -> str:
    """次の取引日（土日スキップ）"""
    d = datetime.strptime(current, '%Y-%m-%d') + timedelta(days=1)
    while d.weekday() >= 5:   # 土日をスキップ
        d += timedelta(days=1)
    return d.strftime('%Y-%m-%d')


# ──────────────────────────────────────────────
# ページ
# ──────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('index.html')


# ──────────────────────────────────────────────
# API
# ──────────────────────────────────────────────

@app.route('/api/portfolio')
def api_portfolio():
    portfolio = load_portfolio()

    # 保有株の現在評価額を計算
    holdings_detail: dict = {}
    holdings_value  = 0.0

    for ticker, h in portfolio['holdings'].items():
        current_price = portfolio['price_history'].get(ticker, [h['avg_price']])[-1]
        unrealized    = (current_price - h['avg_price']) * h['shares']
        value         = current_price * h['shares']
        holdings_value += value
        holdings_detail[ticker] = {
            **h,
            'name':           STOCK_PARAMS.get(ticker, {}).get('name', ticker),
            'current_price':  round(current_price, 1),
            'value':          round(value, 1),
            'unrealized':     round(unrealized, 1),
            'unrealized_pct': round((current_price / h['avg_price'] - 1) * 100, 2),
        }

    total_value     = portfolio['cash'] + holdings_value
    total_return    = total_value - INITIAL_CAPITAL
    return_pct      = (total_value / INITIAL_CAPITAL - 1) * 100
    realized_profit = sum(t.get('profit', 0)
                          for t in portfolio['trade_history']
                          if t['type'] == 'SELL')

    return jsonify({
        'cash':            round(portfolio['cash'], 1),
        'holdings':        holdings_detail,
        'holdings_value':  round(holdings_value, 1),
        'total_value':     round(total_value, 1),
        'total_return':    round(total_return, 1),
        'return_pct':      round(return_pct, 2),
        'realized_profit': round(realized_profit, 1),
        'initial_capital': INITIAL_CAPITAL,
        'trade_count':     len(portfolio['trade_history']),
        'trade_history':   portfolio['trade_history'][-40:],
        'simulation_log':  portfolio.get('simulation_log', [])[-15:],
        'sim_day':         portfolio.get('sim_day', 0),
        'virtual_date':    portfolio.get('virtual_date', ''),
        'started_at':      portfolio.get('started_at', ''),
    })


@app.route('/api/market')
def api_market():
    portfolio = load_portfolio()
    results   = engine.scan_market(portfolio['price_history'])
    return jsonify(results)


@app.route('/api/simulate', methods=['POST'])
def api_simulate():
    portfolio = load_portfolio()

    # 1. 新しい日付を決定
    virtual_date = _next_virtual_date(portfolio.get('virtual_date', '2026-01-05'))

    # 2. GBM で本日の価格を生成（price_history も更新される）
    new_prices, events = simulator.advance_one_day(portfolio['price_history'])

    # 3. チャート日付を更新
    for ticker in STOCK_PARAMS:
        portfolio.setdefault('chart_dates', {}).setdefault(ticker, [])
        portfolio['chart_dates'][ticker].append(virtual_date)
        if len(portfolio['chart_dates'][ticker]) > 120:
            portfolio['chart_dates'][ticker] = portfolio['chart_dates'][ticker][-120:]

    # 4. 取引エンジンで売買判断
    result = engine.simulate_day(
        portfolio   = portfolio,
        new_prices  = new_prices,
        events      = events,
        virtual_date= virtual_date,
    )

    # 5. 状態を更新
    portfolio['sim_day']      = portfolio.get('sim_day', HISTORY_DAYS) + 1
    portfolio['virtual_date'] = virtual_date

    save_portfolio(portfolio)
    return jsonify(result)


@app.route('/api/chart/<ticker>')
def api_chart(ticker: str):
    if ticker not in STOCK_PARAMS:
        return jsonify({'error': '不明なティッカー'}), 400

    portfolio = load_portfolio()
    data = engine.get_chart_data(
        ticker    = ticker,
        portfolio = portfolio,
        ohlcv_fn  = simulator.generate_ohlcv,
    )
    if data is None:
        return jsonify({'error': 'データなし'}), 500
    return jsonify(data)


@app.route('/api/reset', methods=['POST'])
def api_reset():
    if os.path.exists(PORTFOLIO_FILE):
        os.remove(PORTFOLIO_FILE)
    _create_new_portfolio()
    return jsonify({'status': 'ok', 'message': 'リセット完了'})


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
