"""
株式投資シミュレーション - AI取引エンジン

【戦略】スイングトレード
  保有期間目安: 数日〜2週間
  使用指標: RSI・移動平均線(MA)・MACD・ボリンジャーバンド
  リスク管理: 損切り -5% / 利確 +10%
  最大保有銘柄数: 3
  1ポジション当たりの上限: 総資産の28%
"""

import numpy as np
import pandas as pd
from datetime import datetime
from data_generator import STOCK_PARAMS

STOP_LOSS_PCT   = -0.05   # -5%
TAKE_PROFIT_PCT =  0.10   # +10%
MAX_POSITIONS   = 3
POSITION_RATIO  = 0.28
BUY_THRESHOLD   = 3
SELL_THRESHOLD  = 3


class TradingEngine:
    """テクニカル分析 + 売買判断"""

    # ──────────────────────────────────────────
    # テクニカル指標の計算
    # ──────────────────────────────────────────

    def _to_series(self, prices: list[float]) -> pd.Series:
        return pd.Series(prices, dtype=float)

    def _rsi(self, prices: list[float], period: int = 14) -> float:
        s = self._to_series(prices)
        d = s.diff()
        gain = d.where(d > 0, 0.0).ewm(alpha=1/period, adjust=False).mean()
        loss = (-d.where(d < 0, 0.0)).ewm(alpha=1/period, adjust=False).mean()
        rs = gain / loss.replace(0, np.nan)
        rsi = 100 - (100 / (1 + rs))
        return float(rsi.iloc[-1])

    def _ma(self, prices: list[float], period: int) -> list[float]:
        return list(self._to_series(prices).rolling(period).mean())

    def _macd_hist(self, prices: list[float], fast=12, slow=26, sig=9) -> tuple[float, float]:
        """(現在のヒストグラム, 前日のヒストグラム) を返す"""
        s    = self._to_series(prices)
        macd = s.ewm(span=fast, adjust=False).mean() - s.ewm(span=slow, adjust=False).mean()
        sig_ = macd.ewm(span=sig, adjust=False).mean()
        hist = macd - sig_
        return float(hist.iloc[-1]), float(hist.iloc[-2]) if len(hist) > 1 else 0.0

    def _bollinger(self, prices: list[float], period=20, std=2) -> tuple[float, float]:
        """(上限, 下限) を返す"""
        s     = self._to_series(prices)
        ma    = s.rolling(period).mean()
        sigma = s.rolling(period).std()
        return float((ma + std * sigma).iloc[-1]), float((ma - std * sigma).iloc[-1])

    # ──────────────────────────────────────────
    # 銘柄分析
    # ──────────────────────────────────────────

    def analyze_stock(self, ticker: str, price_history: list[float]) -> dict | None:
        if len(price_history) < 30:
            return None

        prices = price_history

        # 指標を計算
        rsi_val  = self._rsi(prices)
        ma5_vals = self._ma(prices, 5)
        ma20_vals = self._ma(prices, 20)
        m_hist, p_hist = self._macd_hist(prices)
        bb_up, bb_lo   = self._bollinger(prices)

        current_price = float(prices[-1])
        prev_price    = float(prices[-2]) if len(prices) > 1 else current_price
        c_ma5  = ma5_vals[-1]
        p_ma5  = ma5_vals[-2] if len(ma5_vals) > 1 else c_ma5
        c_ma20 = ma20_vals[-1]
        p_ma20 = ma20_vals[-2] if len(ma20_vals) > 1 else c_ma20

        # None チェック
        if any(v is None or (isinstance(v, float) and np.isnan(v))
               for v in [c_ma5, p_ma5, c_ma20, p_ma20]):
            return None

        buy_score  = 0
        sell_score = 0
        buy_reasons  = []
        sell_reasons = []

        # ── RSI ──
        if rsi_val <= 25:
            buy_score += 3
            buy_reasons.append({
                'indicator': 'RSI', 'value': f'{rsi_val:.1f}',
                'label': '強い売られすぎ',
                'detail': f'RSI が {rsi_val:.1f} と 25 以下まで低下。強い反発が期待される。',
                'education': 'RSI 25 以下は「強い売られすぎ」ゾーン。バネを限界まで押しつぶした状態に似ており、反発の確率が高まります。',
            })
        elif rsi_val <= 35:
            buy_score += 2
            buy_reasons.append({
                'indicator': 'RSI', 'value': f'{rsi_val:.1f}',
                'label': '売られすぎ',
                'detail': f'RSI={rsi_val:.1f}。35 以下で売られすぎ領域に突入。反発の可能性。',
                'education': 'RSI が 35 以下になると「売られすぎ」のサイン。株価が過度に下落しており、買い戻しが入りやすい。',
            })

        if rsi_val >= 75:
            sell_score += 3
            sell_reasons.append({
                'indicator': 'RSI', 'value': f'{rsi_val:.1f}',
                'label': '強い買われすぎ',
                'detail': f'RSI={rsi_val:.1f}。75 以上で過熱状態。反落リスクが高い。',
                'education': 'RSI 75 以上は「強い買われすぎ」ゾーン。利益確定の売りが集中しやすく、反落の可能性が高まります。',
            })
        elif rsi_val >= 65:
            sell_score += 2
            sell_reasons.append({
                'indicator': 'RSI', 'value': f'{rsi_val:.1f}',
                'label': '買われすぎ傾向',
                'detail': f'RSI={rsi_val:.1f}。やや過熱気味。慎重に対応。',
                'education': 'RSI 65 以上は「やや過熱」のサイン。まだ上昇余地はあるかもしれないが、反落リスクも意識すべきゾーン。',
            })

        # ── 移動平均線クロス ──
        golden = (p_ma5 < p_ma20) and (c_ma5 > c_ma20)
        dead   = (p_ma5 > p_ma20) and (c_ma5 < c_ma20)

        if golden:
            buy_score += 3
            buy_reasons.append({
                'indicator': 'MA',
                'value': f'MA5={c_ma5:.0f} / MA20={c_ma20:.0f}',
                'label': 'ゴールデンクロス発生！',
                'detail': '5日MA が 20日MA を下から上に突き抜けた。上昇トレンドへの転換シグナル。',
                'education': 'ゴールデンクロスは最も有名な買いシグナル。「短期の平均が長期の平均を上回った＝勢いが上向きになった」と解釈します。',
            })
        elif not dead and c_ma5 > c_ma20:
            buy_score += 1
            buy_reasons.append({
                'indicator': 'MA',
                'value': f'MA5={c_ma5:.0f} > MA20={c_ma20:.0f}',
                'label': '上昇トレンド継続',
                'detail': '短期MA が長期MA を上回り、上昇トレンドを維持。',
                'education': '短期線 > 長期線の状態は上昇トレンドの継続を示します。「流れに乗る」のがトレンドフォロー戦略の基本。',
            })

        if dead:
            sell_score += 3
            sell_reasons.append({
                'indicator': 'MA',
                'value': f'MA5={c_ma5:.0f} / MA20={c_ma20:.0f}',
                'label': 'デッドクロス発生！',
                'detail': '5日MA が 20日MA を上から下に突き抜けた。下降トレンドへの転換シグナル。',
                'education': 'デッドクロスは売りシグナル。「勢いが下向きになった」と判断します。保有株は売却を検討するタイミング。',
            })
        elif not golden and c_ma5 < c_ma20:
            sell_score += 1
            sell_reasons.append({
                'indicator': 'MA',
                'value': f'MA5={c_ma5:.0f} < MA20={c_ma20:.0f}',
                'label': '下降トレンド継続',
                'detail': '短期MA が長期MA を下回り、下降トレンドが続いている。',
                'education': '短期線 < 長期線の状態は下降トレンドの継続。トレンドが転換するまで待つのも戦略。',
            })

        # ── MACD ──
        macd_bull = (p_hist < 0) and (m_hist > 0)
        macd_bear = (p_hist > 0) and (m_hist < 0)

        if macd_bull:
            buy_score += 3
            buy_reasons.append({
                'indicator': 'MACD',
                'value': f'ヒスト={m_hist:.3f}',
                'label': 'MACD 上昇転換',
                'detail': 'MACDヒストグラムがマイナスからプラスに転換。上昇モメンタムが発生。',
                'education': 'MACDヒストグラムがマイナス→プラスに転じると「上昇の勢いが生まれた」というサイン。転換点で買うことで、上昇の初動を捉えられます。',
            })
        elif m_hist > 0:
            buy_score += 1
            buy_reasons.append({
                'indicator': 'MACD',
                'value': f'ヒスト={m_hist:.3f}',
                'label': 'MACDプラス圏',
                'detail': 'MACDヒストグラムがプラス圏。上昇の勢いが継続中。',
                'education': 'MACDヒストグラムがプラス圏にある間は「上昇トレンド継続中」のサイン。',
            })

        if macd_bear:
            sell_score += 3
            sell_reasons.append({
                'indicator': 'MACD',
                'value': f'ヒスト={m_hist:.3f}',
                'label': 'MACD 下降転換',
                'detail': 'MACDヒストグラムがプラスからマイナスに転換。下降モメンタムが発生。',
                'education': 'MACDヒストグラムがプラス→マイナスに転じると「勢いが失われた」サイン。ポジション整理のタイミング。',
            })
        elif m_hist < 0:
            sell_score += 1
            sell_reasons.append({
                'indicator': 'MACD',
                'value': f'ヒスト={m_hist:.3f}',
                'label': 'MACDマイナス圏',
                'detail': 'MACDヒストグラムがマイナス圏。下降の勢いが継続中。',
                'education': 'MACDヒストグラムがマイナス圏にある間は「下降トレンド継続中」のサイン。',
            })

        # ── ボリンジャーバンド ──
        if not np.isnan(bb_lo) and current_price < bb_lo:
            buy_score += 2
            buy_reasons.append({
                'indicator': 'BB',
                'value': f'下限={bb_lo:.0f}',
                'label': 'BB下限突破（売られすぎ）',
                'detail': f'価格({current_price:.0f})がBB下限({bb_lo:.0f})を下回った。統計的に過度な下落。',
                'education': 'BB下限を下回ることは全体の約2.5%しか起きない稀な出来事。強い売られすぎのシグナルで、反発が期待されます。',
            })

        if not np.isnan(bb_up) and current_price > bb_up:
            sell_score += 2
            sell_reasons.append({
                'indicator': 'BB',
                'value': f'上限={bb_up:.0f}',
                'label': 'BB上限突破（買われすぎ）',
                'detail': f'価格({current_price:.0f})がBB上限({bb_up:.0f})を上回った。統計的に過度な上昇。',
                'education': 'BB上限の突破は稀な事象。「そろそろ落ち着く頃」という目安で、利益確定のタイミングとして使われます。',
            })

        # 変化率（5日）
        chg5d = (current_price / prices[-6] - 1) * 100 if len(prices) >= 6 else 0.0

        return {
            'ticker':       ticker,
            'name':         STOCK_PARAMS.get(ticker, {}).get('name', ticker),
            'price':        round(current_price, 1),
            'rsi':          round(rsi_val, 1),
            'macd_hist':    round(m_hist, 4),
            'ma5':          round(c_ma5, 1) if c_ma5 else 0,
            'ma20':         round(c_ma20, 1) if c_ma20 else 0,
            'bb_upper':     round(bb_up, 1) if not np.isnan(bb_up) else 0,
            'bb_lower':     round(bb_lo, 1) if not np.isnan(bb_lo) else 0,
            'buy_score':    buy_score,
            'sell_score':   sell_score,
            'net_score':    buy_score - sell_score,
            'buy_reasons':  buy_reasons,
            'sell_reasons': sell_reasons,
            'chg5d':        round(chg5d, 2),
        }

    # ──────────────────────────────────────────
    # 全銘柄スキャン
    # ──────────────────────────────────────────

    def scan_market(self, price_history: dict) -> list[dict]:
        results = []
        for ticker in STOCK_PARAMS:
            if ticker not in price_history:
                continue
            a = self.analyze_stock(ticker, price_history[ticker])
            if a:
                results.append(a)
        return sorted(results, key=lambda x: x['net_score'], reverse=True)

    # ──────────────────────────────────────────
    # 1日シミュレーション
    # ──────────────────────────────────────────

    def simulate_day(self, portfolio: dict, new_prices: dict,
                     events: list, virtual_date: str) -> dict:
        """
        portfolio: 現在の保有状況・現金
        new_prices: 本日の終値（{ticker: price}）
        events: 本日起きたニュースイベント
        virtual_date: 仮想日付
        """
        actions   = []
        log_items = []

        # ── 全銘柄を分析 ──
        analyses: dict[str, dict] = {}
        for ticker in STOCK_PARAMS:
            if ticker not in portfolio.get('price_history', {}):
                continue
            a = self.analyze_stock(ticker, portfolio['price_history'][ticker])
            if a:
                analyses[ticker] = a

        # 現在の総資産（ポジション評価額 + 現金）
        total_value = portfolio['cash']
        for ticker, h in portfolio['holdings'].items():
            price = new_prices.get(ticker, h['avg_price'])
            total_value += h['shares'] * price

        # ━━━━ EXIT チェック（保有株の売り判定） ━━━━
        for ticker in list(portfolio['holdings'].keys()):
            h     = portfolio['holdings'][ticker]
            price = new_prices.get(ticker, h['avg_price'])
            avg   = h['avg_price']
            pnl   = (price - avg) / avg

            reason_key  = None
            reason_text = ''
            education   = ''

            if pnl <= STOP_LOSS_PCT:
                reason_key  = 'stop_loss'
                reason_text = f'損切りライン(-5%)到達。損失: {pnl*100:.1f}%'
                education   = ('損切り(ストップロス)は投資の鉄則。「損失を限定する」ことで残った資金を守り、'
                               '次の機会に備えます。損切りができない投資家ほど大きな損失を被りやすい。')
            elif pnl >= TAKE_PROFIT_PCT:
                reason_key  = 'take_profit'
                reason_text = f'利確ライン(+10%)到達。利益: {pnl*100:.1f}%'
                education   = ('利益確定のタイミング。+10%で確実に利益を積み重ねる戦略。'
                               '「欲張らない」ことが長期的な資産増加につながります。'
                               'リスクリワード比 1:2（損切り5% vs 利確10%）で期待値プラスの取引。')
            elif ticker in analyses and analyses[ticker]['sell_score'] >= SELL_THRESHOLD:
                reason_key  = 'signal'
                reason_text = f'テクニカル売りシグナル (スコア:{analyses[ticker]["sell_score"]}点)'
                education   = ('複数のテクニカル指標が同時に「下落の可能性」を示しています。'
                               'シグナルが重なるほど信頼性が高まります。'
                               'トレンドの転換を早期に察知して損失前に撤退するのがスイングトレードの要諦。')

            if reason_key:
                proceeds = price * h['shares']
                profit   = (price - avg) * h['shares']
                portfolio['cash'] += proceeds
                del portfolio['holdings'][ticker]

                record = {
                    'date':        virtual_date,
                    'type':        'SELL',
                    'ticker':      ticker,
                    'name':        STOCK_PARAMS.get(ticker, {}).get('name', ticker),
                    'shares':      h['shares'],
                    'price':       round(price, 1),
                    'amount':      round(proceeds, 1),
                    'profit':      round(profit, 1),
                    'profit_pct':  round(pnl * 100, 2),
                    'reason_key':  reason_key,
                    'reason_text': reason_text,
                    'education':   education,
                    'sell_signals': analyses.get(ticker, {}).get('sell_reasons', []),
                }
                portfolio['trade_history'].append(record)
                actions.append(record)
                sign = '+' if profit >= 0 else '-'
                log_items.append({
                    'type': 'sell',
                    'text': f'【売】{record["name"]} {h["shares"]}株 @¥{price:,.0f}  '
                            f'{sign}¥{abs(profit):,.0f} ({pnl*100:+.1f}%)',
                    'sub':  reason_text,
                })

        # ━━━━ ENTRY チェック（新規買い判定） ━━━━
        n_pos = len(portfolio['holdings'])
        if n_pos < MAX_POSITIONS:
            candidates = [
                (ticker, analyses[ticker])
                for ticker in analyses
                if ticker not in portfolio['holdings']
                and analyses[ticker]['buy_score'] >= BUY_THRESHOLD
                and analyses[ticker]['net_score'] > 0
            ]
            candidates.sort(key=lambda x: x[1]['buy_score'], reverse=True)

            for ticker, a in candidates:
                if n_pos >= MAX_POSITIONS:
                    break

                price  = a['price']
                budget = min(total_value * POSITION_RATIO, portfolio['cash'] * 0.85)
                shares = int(budget / price)
                if shares <= 0:
                    continue
                cost = shares * price
                if cost > portfolio['cash']:
                    continue

                portfolio['cash'] -= cost
                portfolio['holdings'][ticker] = {
                    'shares':      shares,
                    'avg_price':   price,
                    'buy_date':    virtual_date,
                    'stop_loss':   round(price * (1 + STOP_LOSS_PCT), 1),
                    'take_profit': round(price * (1 + TAKE_PROFIT_PCT), 1),
                }

                record = {
                    'date':        virtual_date,
                    'type':        'BUY',
                    'ticker':      ticker,
                    'name':        STOCK_PARAMS.get(ticker, {}).get('name', ticker),
                    'shares':      shares,
                    'price':       price,
                    'amount':      round(cost, 1),
                    'profit':      0,
                    'profit_pct':  0,
                    'reason_key':  'signal',
                    'reason_text': f'テクニカル買いシグナル (スコア:{a["buy_score"]}点)',
                    'education':   (f'RSI・移動平均線・MACDが同時に買いを示しています。'
                                    f'複数のシグナルが重なる「コンフルエンス」の状態は信頼性が高い。'
                                    f'総資産の約28%({cost:,.0f}円)のみを投資しリスクを分散。'),
                    'buy_signals': a['buy_reasons'],
                    'stop_loss':   portfolio['holdings'][ticker]['stop_loss'],
                    'take_profit': portfolio['holdings'][ticker]['take_profit'],
                }
                portfolio['trade_history'].append(record)
                actions.append(record)
                n_pos += 1

                log_items.append({
                    'type': 'buy',
                    'text': f'【買】{record["name"]} {shares}株 @¥{price:,.0f}  計¥{cost:,.0f}',
                    'sub':  record['reason_text'],
                })

        # 様子見
        if not actions:
            log_items.append({
                'type': 'hold',
                'text': '本日は売買シグナルなし — 様子見',
                'sub':  ('全銘柄を分析しましたが、明確なエントリーポイントが見つかりませんでした。'
                         '「待つのも戦略」— 無理な取引を避けてリスクを抑えます。'),
            })

        # 評価額を計算
        holdings_val = sum(
            portfolio['holdings'][t]['shares'] *
            new_prices.get(t, portfolio['holdings'][t]['avg_price'])
            for t in portfolio['holdings']
        )
        portfolio_val = portfolio['cash'] + holdings_val

        sim_entry = {
            'date':            virtual_date,
            'actions':         actions,
            'log':             log_items,
            'events':          events,
            'portfolio_value': round(portfolio_val, 1),
            'cash':            round(portfolio['cash'], 1),
            'n_trades':        len(actions),
        }
        portfolio.setdefault('simulation_log', []).append(sim_entry)

        return {
            'actions':     actions,
            'log':         log_items,
            'events':      events,
            'market_data': analyses,
            'portfolio':   portfolio,
        }

    # ──────────────────────────────────────────
    # チャートデータ
    # ──────────────────────────────────────────

    def get_chart_data(self, ticker: str, portfolio: dict,
                       ohlcv_fn) -> dict | None:
        if ticker not in portfolio.get('price_history', {}):
            return None

        closes = portfolio['price_history'][ticker]
        n      = len(closes)

        # 日付列を生成
        dates = portfolio.get('chart_dates', {}).get(ticker, [])
        if len(dates) < n:
            # フォールバック: 連番インデックス
            dates = [f'Day {i+1}' for i in range(n)]

        ohlcv = ohlcv_fn(closes)

        # テクニカル指標
        s       = pd.Series(closes, dtype=float)
        ma5     = list(s.rolling(5).mean())
        ma20    = list(s.rolling(20).mean())
        bb_ma   = s.rolling(20).mean()
        bb_std  = s.rolling(20).std()
        bb_up   = list(bb_ma + 2 * bb_std)
        bb_lo   = list(bb_ma - 2 * bb_std)
        rsi_s   = self._compute_rsi_series(closes)

        def safe(arr):
            return [round(float(v), 2) if v is not None and not np.isnan(v) else None
                    for v in arr]

        return {
            'dates':    dates[-n:],
            'close':    safe(closes),
            'open':     safe(ohlcv['open']),
            'high':     safe(ohlcv['high']),
            'low':      safe(ohlcv['low']),
            'volume':   ohlcv['volume'],
            'ma5':      safe(ma5),
            'ma20':     safe(ma20),
            'bb_upper': safe(bb_up),
            'bb_lower': safe(bb_lo),
            'rsi':      safe(rsi_s),
        }

    def _compute_rsi_series(self, prices: list[float]) -> list[float | None]:
        s    = pd.Series(prices, dtype=float)
        d    = s.diff()
        gain = d.where(d > 0, 0.0).ewm(alpha=1/14, adjust=False).mean()
        loss = (-d.where(d < 0, 0.0)).ewm(alpha=1/14, adjust=False).mean()
        rs   = gain / loss.replace(0, np.nan)
        rsi  = 100 - (100 / (1 + rs))
        return [float(v) if not np.isnan(v) else None for v in rsi]
