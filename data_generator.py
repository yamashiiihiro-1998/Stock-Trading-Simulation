"""
株価シミュレーター — 幾何ブラウン運動 (GBM) を使用

【GBM とは】
  実際の金融工学で使われる株価モデル。
  「株価は昨日の価格に確率的な変化率をかけたもの」という考え方。
  式: S(t+dt) = S(t) × exp((μ - σ²/2)×dt + σ×√dt×Z)
  ここで Z は標準正規乱数、μ は期待収益率、σ はボラティリティ。

【特徴】
  - 日本の代表的な株の実際のボラティリティ・期待収益率を使用
  - 全銘柄が市場全体の動きに連動（相関係数0.45）
  - 稀に「ニュースイベント」が発生して大きく動く
  - 価格が極端に外れた場合は平均回帰の力が働く
"""

import numpy as np
from datetime import datetime, timedelta

# ──────────────────────────────────────────────
# 銘柄パラメータ（実際の日本株の統計値に基づく）
# mu: 年間期待収益率, sigma: 年間ボラティリティ
# ──────────────────────────────────────────────
STOCK_PARAMS = {
    '7203.T': {
        'name': 'トヨタ自動車',
        'init_price': 3_200,
        'mu': 0.06,
        'sigma': 0.25,
        'sector': '自動車',
    },
    '6758.T': {
        'name': 'ソニーグループ',
        'init_price': 12_500,
        'mu': 0.09,
        'sigma': 0.31,
        'sector': 'エレクトロニクス',
    },
    '9984.T': {
        'name': 'ソフトバンクグループ',
        'init_price': 8_200,
        'mu': 0.10,
        'sigma': 0.44,
        'sector': '通信・投資',
    },
    '7974.T': {
        'name': '任天堂',
        'init_price': 7_800,
        'mu': 0.08,
        'sigma': 0.26,
        'sector': 'ゲーム',
    },
    '9432.T': {
        'name': 'NTT',
        'init_price': 165,
        'mu': 0.04,
        'sigma': 0.18,
        'sector': '通信',
    },
    '4755.T': {
        'name': '楽天グループ',
        'init_price': 920,
        'mu': 0.06,
        'sigma': 0.50,
        'sector': 'IT・EC',
    },
    '6501.T': {
        'name': '日立製作所',
        'init_price': 4_200,
        'mu': 0.09,
        'sigma': 0.27,
        'sector': '電機・重工',
    },
    '8306.T': {
        'name': '三菱UFJフィナンシャル',
        'init_price': 1_650,
        'mu': 0.07,
        'sigma': 0.28,
        'sector': '金融',
    },
}

# 市場相関係数（株が全体的に連動する度合い）
MARKET_CORR   = 0.45
# 1取引日の時間ステップ（252営業日/年）
DT            = 1 / 252
# ニュースイベントの発生確率（1日あたり）
SHOCK_PROB    = 0.05
# 初期履歴として生成する日数（テクニカル指標の計算に必要）
HISTORY_DAYS  = 92

# ──────────────────────────────────────────────
# 代表的なニュースイベント（ランダムに発生）
# ──────────────────────────────────────────────
NEWS_EVENTS = {
    '7203.T': [
        ('新型EV販売台数が予想を上回る', +0.04),
        ('サプライチェーン問題で生産調整', -0.03),
        ('北米市場シェア拡大の報道', +0.025),
        ('品質問題でリコール発表', -0.04),
    ],
    '6758.T': [
        ('PS新作タイトルが大ヒット', +0.05),
        ('半導体部門の業績改善', +0.035),
        ('映画部門の減益見通し', -0.03),
        ('AI関連事業への大型投資発表', +0.04),
    ],
    '9984.T': [
        ('ARM株の上昇で評価益拡大', +0.05),
        ('投資先スタートアップが上場', +0.04),
        ('ファンドの評価損計上', -0.06),
        ('新規投資計画の発表', +0.03),
    ],
    '7974.T': [
        ('新型ゲーム機の売上好調', +0.05),
        ('人気シリーズの新作発表', +0.04),
        ('海外事業の苦戦で下方修正', -0.03),
        ('サブスクサービス加入者増加', +0.025),
    ],
    '9432.T': [
        ('5G展開計画の前倒し発表', +0.03),
        ('固定回線の解約増加で減収', -0.02),
        ('データセンター事業が好調', +0.025),
        ('設備投資増加で利益圧迫', -0.025),
    ],
    '4755.T': [
        ('金融事業が黒字転換', +0.08),
        ('EC事業のシェア拡大', +0.05),
        ('楽天モバイルの赤字継続', -0.06),
        ('大型増資の観測報道', -0.05),
    ],
    '6501.T': [
        ('データセンター受注が急増', +0.05),
        ('インフラ部門の好業績', +0.04),
        ('半導体製造装置の需要増加', +0.035),
        ('北米プロジェクトの遅延', -0.03),
    ],
    '8306.T': [
        ('日銀の利上げ観測で銀行株上昇', +0.04),
        ('海外事業での運用益拡大', +0.03),
        ('貸し倒れ引当金の積み増し', -0.03),
        ('自社株買いの発表', +0.035),
    ],
}

# 市場全体のニュース
MARKET_NEWS = [
    ('日銀が金融政策の変更を示唆', +0.02),
    ('米FRBの利下げ観測で円安進行', +0.015),
    ('地政学リスクの高まりで全面安', -0.02),
    ('好調な経済指標で株高', +0.015),
    ('機関投資家のリバランス売り', -0.015),
    ('円高進行で輸出株が下落', -0.018),
    ('外資系の買い越しで大幅高', +0.02),
    ('米国市場の急落が波及', -0.025),
]


class PriceSimulator:
    """GBM を用いた株価シミュレーター"""

    def __init__(self, seed: int = None):
        self.rng = np.random.default_rng(seed)

    def generate_initial_history(self) -> dict:
        """
        初期の90日分の株価履歴を生成。
        テクニカル指標（RSI, MACD, ボリンジャーバンド）の計算に必要。
        """
        # 各銘柄の初期価格から出発
        history = {ticker: [float(p['init_price'])]
                   for ticker, p in STOCK_PARAMS.items()}

        for _ in range(HISTORY_DAYS - 1):
            current = {t: history[t][-1] for t in STOCK_PARAMS}
            new_prices, _ = self._generate_next_prices(current)
            for ticker in STOCK_PARAMS:
                history[ticker].append(new_prices[ticker])

        return history

    def advance_one_day(self, history: dict) -> tuple[dict, list]:
        """
        1日分の新しい株価を生成してhistoryに追記。
        返り値: (新しい終値の辞書, ニュースイベントのリスト)
        """
        current = {t: history[t][-1] for t in STOCK_PARAMS}
        new_prices, events = self._generate_next_prices(current)

        for ticker in STOCK_PARAMS:
            history[ticker].append(new_prices[ticker])
            # 最大120日分を保持（メモリ節約）
            if len(history[ticker]) > 120:
                history[ticker] = history[ticker][-120:]

        return new_prices, events

    def _generate_next_prices(self, current: dict) -> tuple[dict, list]:
        """GBM で1日分の株価を生成"""
        events = []

        # ── 市場全体の共通ランダム成分 ──
        market_z      = self.rng.standard_normal()
        market_drift  = 0.0
        market_events = []

        # 市場ニュースの発生（全銘柄に影響）
        if self.rng.random() < 0.08:
            news = MARKET_NEWS[self.rng.integers(len(MARKET_NEWS))]
            market_drift = news[1]
            market_events.append({'text': news[0], 'impact': news[1]})

        new_prices = {}
        for ticker, params in STOCK_PARAMS.items():
            mu    = params['mu']
            sigma = params['sigma']
            price = current[ticker]
            init  = params['init_price']

            # 固有のランダム成分
            idio_z = self.rng.standard_normal()

            # 市場成分 + 固有成分を合成
            z = (np.sqrt(MARKET_CORR) * market_z +
                 np.sqrt(1 - MARKET_CORR) * idio_z)

            # GBM 収益率
            ret = (mu - sigma**2 / 2) * DT + sigma * np.sqrt(DT) * z + market_drift

            # 銘柄固有のニュースイベント（稀に発生）
            if self.rng.random() < SHOCK_PROB and ticker in NEWS_EVENTS:
                event_options = NEWS_EVENTS[ticker]
                chosen        = event_options[self.rng.integers(len(event_options))]
                ret          += chosen[1]
                events.append({
                    'ticker': ticker,
                    'name':   params['name'],
                    'text':   chosen[0],
                    'impact': round(chosen[1] * 100, 1),
                })

            new_price = price * np.exp(ret)

            # 平均回帰（価格が初期値の±70%を超えたら引き戻す）
            ratio = new_price / init
            if ratio > 1.80:
                new_price *= 0.985
            elif ratio > 1.60:
                new_price *= 0.992
            elif ratio < 0.35:
                new_price *= 1.015
            elif ratio < 0.50:
                new_price *= 1.008

            new_prices[ticker] = round(float(new_price), 1)

        # 市場ニュースをイベントリストに追加
        for me in market_events:
            events.append({
                'ticker': 'MARKET',
                'name':   '市場全体',
                'text':   me['text'],
                'impact': round(me['impact'] * 100, 1),
            })

        return new_prices, events

    def generate_ohlcv(self, close_history: list[float]) -> dict:
        """
        終値履歴から OHLCV データを生成（チャート表示用）
        Open/High/Low/Volume は終値から統計的に生成
        """
        closes = close_history
        n      = len(closes)
        rng    = np.random.default_rng(42)  # 再現性のため固定シード

        opens   = [closes[0]]
        highs   = []
        lows    = []
        volumes = []

        for i in range(1, n):
            # Open: 前日終値 ± 小さなギャップ
            gap   = rng.normal(0, 0.004)
            o     = closes[i - 1] * (1 + gap)
            opens.append(round(float(o), 1))

        for i in range(n):
            c = closes[i]
            o = opens[i]
            # High/Low: Open と Close の間 + ランダムな振れ幅
            hi_extra  = abs(rng.normal(0, 0.008)) * c
            lo_extra  = abs(rng.normal(0, 0.008)) * c
            h         = max(o, c) + hi_extra
            lo        = min(o, c) - lo_extra
            highs.append(round(float(h), 1))
            lows.append(round(float(lo), 1))

            # Volume: 価格変動が大きいほど出来高も増える
            base_vol  = 1_000_000
            chg       = abs(c / opens[i] - 1) if opens[i] > 0 else 0
            vol_mult  = 1 + chg * 10 + rng.exponential(0.3)
            volumes.append(int(base_vol * vol_mult))

        return {
            'open':   opens,
            'high':   highs,
            'low':    lows,
            'close':  closes,
            'volume': volumes,
        }


def get_trading_dates(start_offset_days: int, n_days: int) -> list[str]:
    """取引日の日付リストを生成（土日をスキップ）"""
    dates = []
    d     = datetime(2026, 1, 5) - timedelta(days=start_offset_days)
    count = 0
    while count < n_days:
        if d.weekday() < 5:  # 月〜金
            dates.append(d.strftime('%Y-%m-%d'))
            count += 1
        d += timedelta(days=1)
    return dates
