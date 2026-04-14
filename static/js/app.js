/* ═══════════════════════════════════════════
   Claude AI 株式投資シミュレーター — フロントエンド
   ═══════════════════════════════════════════ */

'use strict';

// ──────────────────────────────────────────────
// グローバル状態
// ──────────────────────────────────────────────
let priceChart    = null;
let rsiChart      = null;
let volumeChart   = null;
let equityChart   = null;
let portfolioData = null;

// ──────────────────────────────────────────────
// 初期化
// ──────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  refreshPortfolio();
  loadMarket();
  initEquityChart();
});

// 高速シミュレーション (5日)
async function runFastSimulation() {
  const btn = document.getElementById('btnFast');
  btn.disabled = true;
  btn.textContent = '実行中...';
  for (let i = 0; i < 5; i++) {
    await runSimulation(true);
    await new Promise(r => setTimeout(r, 300));
  }
  btn.disabled = false;
  btn.textContent = '×5 高速';
  await refreshPortfolio();
}

// ──────────────────────────────────────────────
// タブ切り替え
// ──────────────────────────────────────────────
function switchTab(name) {
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
  event.currentTarget.classList.add('active');
  document.getElementById('tab' + name.charAt(0).toUpperCase() + name.slice(1)).classList.add('active');

  if (name === 'chart') {
    const ticker = document.getElementById('tickerSelect').value;
    loadChart(ticker);
  }
  if (name === 'history') {
    renderTradeHistory();
  }
}

// ──────────────────────────────────────────────
// ポートフォリオ取得 & 表示
// ──────────────────────────────────────────────
async function refreshPortfolio() {
  try {
    const res  = await fetch('/api/portfolio');
    const data = await res.json();
    portfolioData = data;

    // ヘッダー
    setText('hdrTotal', fmt(data.total_value));
    setValColor('hdrReturn', fmt(data.total_return, true), data.total_return);
    setValColor('hdrPct',    fmtPct(data.return_pct),     data.return_pct);
    setText('hdrCash',   fmt(data.cash));
    setText('hdrTrades', data.trade_count + '回');
    setText('hdrDate',   data.virtual_date || '—');

    // 保有ポジション
    renderHoldings(data.holdings);

    // 資産推移チャート
    if (data.simulation_log && data.simulation_log.length > 0) {
      updateEquityChart(data.simulation_log);
    }

    return data;
  } catch (e) {
    console.error('Portfolio fetch error:', e);
  }
}

function renderHoldings(holdings) {
  const container = document.getElementById('holdingsContainer');
  const keys = Object.keys(holdings);
  document.getElementById('holdingCount').textContent = keys.length;

  if (keys.length === 0) {
    container.innerHTML = '<div class="empty-state">保有株なし</div>';
    return;
  }

  container.innerHTML = keys.map(ticker => {
    const h   = holdings[ticker];
    const pnl = h.unrealized;
    const pct = h.unrealized_pct;
    const cls = pnl >= 0 ? 'pos' : 'neg';
    const sign = pnl >= 0 ? '+' : '';

    return `
      <div class="holding-card" onclick="switchToChart('${ticker}')">
        <div class="holding-name">${h.name}</div>
        <div class="holding-ticker">${ticker}</div>
        <div class="holding-row">
          <span class="holding-price">¥${h.current_price.toLocaleString()} × ${h.shares}株</span>
          <span class="holding-pnl ${cls}">${sign}¥${Math.abs(pnl).toLocaleString('ja-JP', {maximumFractionDigits:0})} (${sign}${pct.toFixed(1)}%)</span>
        </div>
        <div class="holding-row">
          <span style="color:var(--muted);font-size:10px">評価額: ¥${h.value.toLocaleString('ja-JP', {maximumFractionDigits:0})}</span>
        </div>
        <div class="holding-levels">
          <span class="level-chip chip-sl">損切 ¥${h.stop_loss.toLocaleString()}</span>
          <span class="level-chip chip-tp">利確 ¥${h.take_profit.toLocaleString()}</span>
        </div>
      </div>
    `;
  }).join('');
}

function switchToChart(ticker) {
  document.getElementById('tickerSelect').value = ticker;
  document.querySelectorAll('.tab').forEach((t, i) => {
    t.classList.remove('active');
    if (i === 1) t.classList.add('active');  // chartタブ
  });
  document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
  document.getElementById('tabChart').classList.add('active');
  loadChart(ticker);
}

// ──────────────────────────────────────────────
// マーケットスキャン
// ──────────────────────────────────────────────
async function loadMarket() {
  const grid = document.getElementById('marketGrid');
  grid.innerHTML = '<div class="loading"><span class="spinner">⟳</span> 全銘柄をスキャン中...</div>';

  try {
    const res  = await fetch('/api/market');
    const data = await res.json();
    renderMarketGrid(data);
  } catch (e) {
    grid.innerHTML = '<div class="loading">データ取得エラー。しばらくしてから再試行してください。</div>';
  }
}

function renderMarketGrid(stocks) {
  const grid = document.getElementById('marketGrid');
  if (!stocks || stocks.length === 0) {
    grid.innerHTML = '<div class="empty-state">データなし</div>';
    return;
  }

  grid.innerHTML = stocks.map(s => {
    const net  = s.net_score;
    let sigClass = 'neutral', sigText = '様子見';
    if (net >= 5)      { sigClass = 'strong-buy';  sigText = '🔥 強い買いシグナル'; }
    else if (net >= 2) { sigClass = 'buy';          sigText = '✅ 買いシグナル'; }
    else if (net <= -5){ sigClass = 'strong-sell';  sigText = '🚨 強い売りシグナル'; }
    else if (net <= -2){ sigClass = 'sell';         sigText = '⚠️ 売りシグナル'; }

    const cardClass = sigClass !== 'neutral' ? `signal-${sigClass}` : '';
    const chgCls = s.chg5d >= 0 ? 'pos' : 'neg';
    const sign5d = s.chg5d >= 0 ? '+' : '';
    const rsiCls = s.rsi <= 35 ? 'pos' : s.rsi >= 65 ? 'neg' : '';

    // 買い/売りの理由チップ
    const buyChips  = (s.buy_reasons || []).map(r =>
      `<span class="reason-chip buy">▲ ${r.indicator}: ${r.label}</span>`).join('');
    const sellChips = (s.sell_reasons || []).map(r =>
      `<span class="reason-chip sell">▼ ${r.indicator}: ${r.label}</span>`).join('');

    return `
      <div class="stock-card ${cardClass}" onclick="showStockDetail('${s.ticker}', ${JSON.stringify(s).replace(/"/g,'&quot;')})">
        <div class="stock-header">
          <div>
            <div class="stock-name">${s.name}</div>
            <div class="stock-ticker">${s.ticker}</div>
          </div>
          <div style="text-align:right">
            <div class="stock-price">¥${s.price.toLocaleString()}</div>
            <div class="stock-chg ${chgCls}">${sign5d}${s.chg5d}% (5日)</div>
          </div>
        </div>

        <div class="stock-indicators">
          <div class="ind-item"><span class="ind-label">RSI</span><span class="ind-value ${rsiCls}">${s.rsi}</span></div>
          <div class="ind-item"><span class="ind-label">MACD</span><span class="ind-value ${s.macd_hist>=0?'pos':'neg'}">${s.macd_hist>=0?'+':''}${s.macd_hist}</span></div>
          <div class="ind-item"><span class="ind-label">MA5</span><span class="ind-value">${s.ma5.toLocaleString()}</span></div>
          <div class="ind-item"><span class="ind-label">MA20</span><span class="ind-value">${s.ma20.toLocaleString()}</span></div>
        </div>

        <div class="signal-bar ${sigClass}">${sigText} (スコア: ${net>0?'+':''}${net})</div>

        <div class="reasons-list">
          ${buyChips}${sellChips}
        </div>
      </div>
    `;
  }).join('');
}

function showStockDetail(ticker, stockData) {
  // チャートに切り替えて表示
  document.getElementById('tickerSelect').value = ticker;
  document.querySelectorAll('.tab').forEach((t, i) => {
    t.classList.remove('active');
    if (i === 1) t.classList.add('active');
  });
  document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
  document.getElementById('tabChart').classList.add('active');
  loadChart(ticker);
}

// ──────────────────────────────────────────────
// シミュレーション実行
// ──────────────────────────────────────────────
async function runSimulation(silent = false) {
  const btn = document.getElementById('btnSimulate');
  btn.disabled = true;
  if (!silent) btn.innerHTML = '<span class="spinner">⟳</span> 分析中...';

  // AI思考中表示
  const thought = document.getElementById('aiThought');
  thought.innerHTML = `
    <div class="ai-bubble processing">
      <p><strong>🤖 全銘柄を分析中...</strong></p>
      <p>RSI・移動平均線・MACD・ボリンジャーバンドを計算しています。</p>
      <p>売買シグナルを確認し、保有ポジションのリスクも確認します。</p>
    </div>
  `;

  try {
    const res  = await fetch('/api/simulate', { method: 'POST' });
    const data = await res.json();

    if (!silent) renderSimulationResult(data);
    renderNewsEvents(data.events);
    if (!silent) await refreshPortfolio();

    if (!silent) {
      // ログ更新
      const logItems = data.log || [];
      const logEl    = document.getElementById('activityLog');
      logEl.innerHTML = logItems.map(item => `
        <div class="log-item ${item.type}">
          <div class="log-text">${item.text}</div>
          <div class="log-sub">${item.sub}</div>
        </div>
      `).join('') || '<div class="empty-state">アクティビティなし</div>';

      // 取引履歴も更新
      renderTradeHistory();
    }

  } catch (e) {
    if (!silent) {
      document.getElementById('aiThought').innerHTML = `
        <div class="ai-bubble">
          <p style="color:var(--danger)">エラーが発生しました: ${e.message}</p>
        </div>
      `;
    }
  } finally {
    btn.disabled = false;
    if (!silent) btn.innerHTML = '<span class="btn-icon">▶</span> 1日シミュレーション';
  }
}

function renderSimulationResult(data) {
  const thought = document.getElementById('aiThought');
  const actions = data.actions || [];
  const log     = data.log     || [];

  let html = '';

  if (actions.length === 0) {
    html += `
      <div class="ai-bubble">
        <div class="ai-action">
          <div class="ai-action-icon">⏸️</div>
          <div class="ai-action-content">
            <div class="ai-action-title hold">様子見判断</div>
            <div class="ai-action-body">${log[0]?.sub || '明確なシグナルがありませんでした。'}</div>
          </div>
        </div>
      </div>
    `;
  } else {
    html += '<div class="ai-bubble">';
    actions.forEach(action => {
      const isBuy  = action.type === 'BUY';
      const cls    = isBuy ? 'buy' : 'sell';
      const icon   = isBuy ? '🟢' : (action.reason_key === 'stop_loss' ? '🛑' : action.reason_key === 'take_profit' ? '🎯' : '🔴');
      const title  = isBuy
        ? `【買い】${action.name} ${action.shares}株 @¥${action.price.toLocaleString()}`
        : `【売り】${action.name} ${action.shares}株 @¥${action.price.toLocaleString()}`;

      let body = `<strong>理由：</strong>${action.reason_text}<br>`;

      const signals = isBuy ? (action.buy_signals || []) : (action.sell_signals || []);
      if (signals.length > 0) {
        body += '<br>' + signals.map(s =>
          `✅ <strong>${s.indicator}</strong>: ${s.label} — ${s.detail}`
        ).join('<br>');
      }

      if (!isBuy && action.profit !== 0) {
        const sign = action.profit >= 0 ? '+' : '';
        body += `<br><br><strong>損益：</strong><span class="${action.profit>=0?'pos':'neg'}">${sign}¥${action.profit.toLocaleString('ja-JP', {maximumFractionDigits:0})} (${sign}${action.profit_pct.toFixed(1)}%)</span>`;
      }

      if (isBuy) {
        body += `<br><br>🛑 損切ライン: ¥${action.stop_loss?.toLocaleString()} | 🎯 利確ライン: ¥${action.take_profit?.toLocaleString()}`;
      }

      body += `<br><br><em style="color:var(--primary);font-size:11px">💡 ${action.education}</em>`;

      html += `
        <div class="ai-action">
          <div class="ai-action-icon">${icon}</div>
          <div class="ai-action-content">
            <div class="ai-action-title ${cls}">${title}</div>
            <div class="ai-action-body">${body}</div>
          </div>
        </div>
        <hr class="divider">
      `;
    });
    html += '</div>';
  }

  thought.innerHTML = html;
}

// ──────────────────────────────────────────────
// 取引履歴
// ──────────────────────────────────────────────
function renderTradeHistory() {
  if (!portfolioData) return;

  const container = document.getElementById('tradeHistory');
  const history   = (portfolioData.trade_history || []).slice().reverse();

  if (history.length === 0) {
    container.innerHTML = '<div class="empty-state">取引履歴なし</div>';
    return;
  }

  container.innerHTML = history.map(t => {
    const isBuy  = t.type === 'BUY';
    const cls    = isBuy ? 'buy' : 'sell';
    const label  = isBuy ? '買い' : '売り';
    const pnlStr = (!isBuy && t.profit !== 0)
      ? `<span class="${t.profit>=0?'pos':'neg'}">${t.profit>=0?'+':''}¥${Math.abs(t.profit).toLocaleString('ja-JP',{maximumFractionDigits:0})} (${t.profit>=0?'+':''}${t.profit_pct.toFixed(1)}%)</span>`
      : '';
    const reasonIcon = !isBuy
      ? (t.reason_key === 'stop_loss' ? '🛑 損切' : t.reason_key === 'take_profit' ? '🎯 利確' : '📊 シグナル')
      : '📊 シグナル';

    return `
      <div class="trade-item ${cls}" onclick="showTradeModal(${JSON.stringify(t).replace(/"/g,'&quot;')})">
        <div class="trade-header">
          <span class="trade-badge ${cls}">${label}</span>
          <span class="trade-name">${t.name}</span>
          <span class="trade-date">${t.date}</span>
        </div>
        <div class="trade-meta">
          <span>¥${t.price.toLocaleString()} × ${t.shares}株</span>
          <span>計 ¥${t.amount.toLocaleString()}</span>
          ${pnlStr ? `<span>${pnlStr}</span>` : ''}
        </div>
        <div class="trade-reason">${reasonIcon}: ${t.reason_text}</div>
        <div class="trade-hint">クリックで詳細表示 →</div>
      </div>
    `;
  }).join('');
}

// ──────────────────────────────────────────────
// モーダル：取引詳細
// ──────────────────────────────────────────────
function showTradeModal(trade) {
  const isBuy = trade.type === 'BUY';
  const modal = document.getElementById('modal');
  const title = document.getElementById('modalTitle');
  const body  = document.getElementById('modalBody');

  title.textContent = `${isBuy ? '🟢 買い注文' : '🔴 売り注文'} — ${trade.name}`;

  const signals = isBuy ? (trade.buy_signals || []) : (trade.sell_signals || []);
  const signalHtml = signals.length > 0 ? `
    <div class="modal-section">
      <h3>${isBuy ? '✅ 買いシグナル' : '⚠️ 売りシグナル'}</h3>
      ${signals.map(s => `
        <div class="signal-row">
          <div class="signal-icon">${isBuy ? '📈' : '📉'}</div>
          <div class="signal-info">
            <div class="signal-label">${s.indicator}: ${s.label}（値: ${s.value}）</div>
            <div class="signal-detail">${s.detail}</div>
            <div class="signal-edu">💡 ${s.education}</div>
          </div>
        </div>
      `).join('')}
    </div>
  ` : '';

  const pnlHtml = !isBuy && trade.profit !== 0 ? `
    <div class="profit-box">
      <div class="profit-chip">
        <div class="profit-chip-label">損益(円)</div>
        <div class="profit-chip-value ${trade.profit>=0?'pos':'neg'}">${trade.profit>=0?'+':''}¥${Math.abs(trade.profit).toLocaleString('ja-JP',{maximumFractionDigits:0})}</div>
      </div>
      <div class="profit-chip">
        <div class="profit-chip-label">損益率</div>
        <div class="profit-chip-value ${trade.profit>=0?'pos':'neg'}">${trade.profit>=0?'+':''}${trade.profit_pct.toFixed(2)}%</div>
      </div>
    </div>
  ` : '';

  const riskHtml = isBuy ? `
    <div class="modal-section">
      <h3>🎯 リスク管理</h3>
      <div class="profit-box">
        <div class="profit-chip">
          <div class="profit-chip-label">🛑 損切ライン</div>
          <div class="profit-chip-value neg">¥${trade.stop_loss?.toLocaleString()}</div>
          <div style="font-size:10px;color:var(--muted)">-5%</div>
        </div>
        <div class="profit-chip">
          <div class="profit-chip-label">🎯 利確ライン</div>
          <div class="profit-chip-value pos">¥${trade.take_profit?.toLocaleString()}</div>
          <div style="font-size:10px;color:var(--muted)">+10%</div>
        </div>
      </div>
    </div>
  ` : '';

  body.innerHTML = `
    <div class="modal-section">
      <h3>基本情報</h3>
      <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px">
        <div class="profit-chip">
          <div class="profit-chip-label">銘柄</div>
          <div style="font-size:13px;font-weight:700;margin-top:4px">${trade.name}</div>
          <div style="font-size:10px;color:var(--muted)">${trade.ticker}</div>
        </div>
        <div class="profit-chip">
          <div class="profit-chip-label">約定価格</div>
          <div class="profit-chip-value">¥${trade.price.toLocaleString()}</div>
        </div>
        <div class="profit-chip">
          <div class="profit-chip-label">数量 / 金額</div>
          <div style="font-size:13px;font-weight:700;margin-top:4px">${trade.shares}株</div>
          <div style="font-size:11px;color:var(--muted)">¥${trade.amount.toLocaleString()}</div>
        </div>
      </div>
      ${pnlHtml}
    </div>

    <div class="modal-section">
      <h3>判断理由</h3>
      <div class="ai-bubble">
        <p><strong>${trade.reason_text}</strong></p>
        <p style="margin-top:6px;font-size:11px;color:var(--primary)">${trade.education}</p>
      </div>
    </div>

    ${signalHtml}
    ${riskHtml}

    <div style="font-size:10px;color:var(--muted2);margin-top:10px">取引日時: ${trade.date}</div>
  `;

  modal.classList.add('open');
}

function closeModal() {
  document.getElementById('modal').classList.remove('open');
}

// ──────────────────────────────────────────────
// チャート描画
// ──────────────────────────────────────────────
async function loadChart(ticker) {
  ['priceChart', 'rsiChart', 'volumeChart'].forEach(id => {
    const el = document.getElementById(id);
    if (el) {
      const ctx = el.getContext('2d');
      ctx.clearRect(0, 0, el.width, el.height);
    }
  });

  try {
    const res  = await fetch(`/api/chart/${ticker}`);
    const data = await res.json();
    if (data.error) { console.error(data.error); return; }

    renderPriceChart(data);
    renderRsiChart(data);
    renderVolumeChart(data);
  } catch (e) {
    console.error('Chart error:', e);
  }
}

function renderPriceChart(data) {
  const ctx = document.getElementById('priceChart').getContext('2d');
  if (priceChart) priceChart.destroy();

  priceChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels: data.dates,
      datasets: [
        {
          label: '終値',
          data: data.close,
          borderColor: '#58a6ff',
          backgroundColor: 'rgba(88,166,255,0.05)',
          borderWidth: 2,
          pointRadius: 0,
          fill: true,
          tension: 0.1,
          order: 3,
        },
        {
          label: 'BB上限',
          data: data.bb_upper,
          borderColor: 'rgba(100,200,100,0.4)',
          borderWidth: 1,
          borderDash: [3,3],
          pointRadius: 0,
          fill: false,
          order: 4,
        },
        {
          label: 'BB下限',
          data: data.bb_lower,
          borderColor: 'rgba(100,200,100,0.4)',
          backgroundColor: 'rgba(100,200,100,0.05)',
          borderWidth: 1,
          borderDash: [3,3],
          pointRadius: 0,
          fill: '-1',
          order: 5,
        },
        {
          label: 'MA5',
          data: data.ma5,
          borderColor: '#f0c060',
          borderWidth: 1.5,
          pointRadius: 0,
          fill: false,
          order: 2,
        },
        {
          label: 'MA20',
          data: data.ma20,
          borderColor: '#ff6060',
          borderWidth: 1.5,
          pointRadius: 0,
          fill: false,
          order: 1,
        },
      ],
    },
    options: chartOptions('価格 (¥)'),
  });
}

function renderRsiChart(data) {
  const ctx = document.getElementById('rsiChart').getContext('2d');
  if (rsiChart) rsiChart.destroy();

  rsiChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels: data.dates,
      datasets: [
        {
          label: 'RSI',
          data: data.rsi,
          borderColor: '#a78bfa',
          borderWidth: 1.5,
          pointRadius: 0,
          fill: false,
          tension: 0.1,
        },
        // 70ライン
        {
          label: '過熱 (70)',
          data: data.dates.map(() => 70),
          borderColor: 'rgba(248,81,73,0.4)',
          borderDash: [4,4],
          borderWidth: 1,
          pointRadius: 0,
          fill: false,
        },
        // 30ライン
        {
          label: '売られすぎ (30)',
          data: data.dates.map(() => 30),
          borderColor: 'rgba(63,185,80,0.4)',
          borderDash: [4,4],
          borderWidth: 1,
          pointRadius: 0,
          fill: false,
        },
      ],
    },
    options: {
      ...chartOptions('RSI'),
      scales: {
        x: { display: false },
        y: {
          min: 0, max: 100,
          grid: { color: 'rgba(255,255,255,0.05)' },
          ticks: { color: '#8b949e', font: { size: 10 }, stepSize: 25 },
        },
      },
    },
  });
}

function renderVolumeChart(data) {
  const ctx = document.getElementById('volumeChart').getContext('2d');
  if (volumeChart) volumeChart.destroy();

  volumeChart = new Chart(ctx, {
    type: 'bar',
    data: {
      labels: data.dates,
      datasets: [{
        label: '出来高',
        data: data.volume,
        backgroundColor: 'rgba(88,166,255,0.3)',
        borderColor: 'rgba(88,166,255,0.5)',
        borderWidth: 0,
      }],
    },
    options: {
      ...chartOptions('出来高'),
      scales: {
        x: { display: false },
        y: {
          grid: { color: 'rgba(255,255,255,0.05)' },
          ticks: {
            color: '#8b949e',
            font: { size: 10 },
            callback: v => v >= 1e6 ? (v/1e6).toFixed(0)+'M' : v >= 1e3 ? (v/1e3).toFixed(0)+'K' : v,
          },
        },
      },
    },
  });
}

function chartOptions(yLabel) {
  return {
    responsive: true,
    maintainAspectRatio: false,
    interaction: { mode: 'index', intersect: false },
    plugins: {
      legend: { display: false },
      tooltip: {
        backgroundColor: '#161b22',
        borderColor: '#30363d',
        borderWidth: 1,
        titleColor: '#e6edf3',
        bodyColor: '#8b949e',
        callbacks: {
          label: ctx => `${ctx.dataset.label}: ${ctx.parsed.y?.toLocaleString('ja-JP') ?? '—'}`,
        },
      },
    },
    scales: {
      x: {
        grid: { color: 'rgba(255,255,255,0.03)' },
        ticks: {
          color: '#8b949e',
          font: { size: 10 },
          maxTicksLimit: 8,
          maxRotation: 0,
        },
      },
      y: {
        position: 'right',
        grid: { color: 'rgba(255,255,255,0.05)' },
        ticks: {
          color: '#8b949e',
          font: { size: 10 },
          callback: v => '¥' + v.toLocaleString('ja-JP'),
        },
      },
    },
  };
}

// ──────────────────────────────────────────────
// 資産推移チャート
// ──────────────────────────────────────────────
function initEquityChart() {
  const ctx = document.getElementById('equityChart').getContext('2d');
  equityChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels: [],
      datasets: [{
        data: [],
        borderColor: '#58a6ff',
        backgroundColor: 'rgba(88,166,255,0.1)',
        borderWidth: 2,
        pointRadius: 3,
        fill: true,
        tension: 0.3,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: { label: ctx => '¥' + ctx.parsed.y.toLocaleString() },
        },
      },
      scales: {
        x: { display: false },
        y: {
          grid: { color: 'rgba(255,255,255,0.05)' },
          ticks: {
            color: '#8b949e',
            font: { size: 9 },
            callback: v => '¥' + (v/1000).toFixed(0) + 'k',
          },
        },
      },
    },
  });
}

function updateEquityChart(simLog) {
  if (!equityChart || !simLog || simLog.length === 0) return;

  // 開始点を追加
  const labels = ['開始', ...simLog.map(s => s.date.slice(5, 10))];
  const values = [100000, ...simLog.map(s => s.portfolio_value)];

  equityChart.data.labels   = labels;
  equityChart.data.datasets[0].data = values;

  // 色: 元本以上なら青、以下なら赤
  const last = values[values.length - 1];
  equityChart.data.datasets[0].borderColor =
    last >= 100000 ? '#3fb950' : '#f85149';
  equityChart.data.datasets[0].backgroundColor =
    last >= 100000 ? 'rgba(63,185,80,0.1)' : 'rgba(248,81,73,0.1)';

  equityChart.update();
}

// ──────────────────────────────────────────────
// リセット
// ──────────────────────────────────────────────
async function resetPortfolio() {
  if (!confirm('ポートフォリオをリセットします。取引履歴もすべて削除されます。よろしいですか？')) return;

  await fetch('/api/reset', { method: 'POST' });
  portfolioData = null;
  document.getElementById('holdingsContainer').innerHTML = '<div class="empty-state">保有株なし</div>';
  document.getElementById('activityLog').innerHTML = '<div class="empty-state">シミュレーションを実行してください</div>';
  document.getElementById('tradeHistory').innerHTML = '<div class="empty-state">取引履歴なし</div>';
  document.getElementById('aiThought').innerHTML = `
    <div class="ai-bubble">
      <p>リセットしました。「1日シミュレーション」ボタンで再開できます。</p>
    </div>
  `;
  initEquityChart();
  await refreshPortfolio();
}

// ──────────────────────────────────────────────
// ユーティリティ
// ──────────────────────────────────────────────
function fmt(val, withSign = false) {
  if (val === null || val === undefined) return '¥—';
  const sign = withSign && val >= 0 ? '+' : '';
  return sign + '¥' + Math.abs(val).toLocaleString('ja-JP', { maximumFractionDigits: 0 });
}

function fmtPct(val) {
  if (val === null || val === undefined) return '—%';
  const sign = val >= 0 ? '+' : '';
  return sign + val.toFixed(2) + '%';
}

function setText(id, text) {
  const el = document.getElementById(id);
  if (el) el.textContent = text;
}

// ニュースイベント表示
function renderNewsEvents(events) {
  const sec  = document.getElementById('newsSection');
  const cont = document.getElementById('newsContainer');
  if (!events || events.length === 0) {
    sec.style.display = 'none';
    return;
  }
  sec.style.display = 'block';
  cont.innerHTML = events.map(e => {
    const sign = e.impact >= 0 ? '+' : '';
    const cls  = e.impact >= 0 ? 'pos' : 'neg';
    return `
      <div style="padding:6px 0;border-bottom:1px solid var(--border);font-size:11px">
        <span style="color:var(--muted)">${e.name}</span><br>
        <span>${e.text}</span>
        <span class="${cls}" style="margin-left:8px;font-weight:700">${sign}${e.impact}%</span>
      </div>
    `;
  }).join('');
}

function setValColor(id, text, val) {
  const el = document.getElementById(id);
  if (!el) return;
  el.textContent = text;
  el.className = 'metric-value ' + (val > 0 ? 'pos' : val < 0 ? 'neg' : 'neu');
}
