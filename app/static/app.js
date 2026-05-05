const state = {
  snapshot: null,
  selectedTicker: null,
  socket: null,
  controlsHydrated: false,
  optionSignature: "",
};

const el = {
  summaryGrid: document.getElementById("summary-grid"),
  watchlistBody: document.getElementById("watchlist-body"),
  marketTimestamp: document.getElementById("market-timestamp"),
  refreshMarketsBtn: document.getElementById("refresh-markets-btn"),
  focusExchange: document.getElementById("focus-exchange"),
  focusMarketCard: document.getElementById("focus-market-card"),
  ordersBody: document.getElementById("orders-body"),
  positionsBody: document.getElementById("positions-body"),
  fillsList: document.getElementById("fills-list"),
  logsList: document.getElementById("logs-list"),
  adapterGrid: document.getElementById("adapter-grid"),
  arbCard: document.getElementById("arb-card"),
  strategyForm: document.getElementById("strategy-form"),
  strategyFocus: document.getElementById("strategy-focus"),
  strategyOrderSize: document.getElementById("strategy-order-size"),
  strategyEdge: document.getElementById("strategy-edge"),
  strategyProfit: document.getElementById("strategy-profit"),
  strategyCooldown: document.getElementById("strategy-cooldown"),
  strategyMaxOpen: document.getElementById("strategy-max-open"),
  strategyEnabled: document.getElementById("strategy-enabled"),
  strategySignalCard: document.getElementById("strategy-signal-card"),
  riskForm: document.getElementById("risk-form"),
  riskMaxPosition: document.getElementById("risk-max-position"),
  riskMaxGross: document.getElementById("risk-max-gross"),
  riskMaxLoss: document.getElementById("risk-max-loss"),
  riskKillSwitch: document.getElementById("risk-kill-switch"),
  riskMeter: document.getElementById("risk-meter"),
  orderForm: document.getElementById("order-form"),
  orderTicker: document.getElementById("order-ticker"),
  orderSide: document.getElementById("order-side"),
  orderAction: document.getElementById("order-action"),
  orderPrice: document.getElementById("order-price"),
  orderQuantity: document.getElementById("order-quantity"),
  orderPostOnly: document.getElementById("order-post-only"),
  paperModeBtn: document.getElementById("paper-mode-btn"),
  liveModeBtn: document.getElementById("live-mode-btn"),
  resetPaperBtn: document.getElementById("reset-paper-btn"),
  emergencyStopBtn: document.getElementById("emergency-stop-btn"),
  toast: document.getElementById("toast"),
};

function formatMoney(value) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 2,
  }).format(value || 0);
}

function formatPercentFromUnit(value) {
  return `${(value * 100).toFixed(1)}%`;
}

function formatSigned(value, digits = 2) {
  const number = Number(value || 0);
  return `${number >= 0 ? "+" : ""}${number.toFixed(digits)}`;
}

function formatHoursToClose(hours) {
  if (hours === null || hours === undefined || !Number.isFinite(Number(hours))) {
    return "Unknown";
  }
  const numericHours = Math.max(0, Number(hours));
  if (numericHours < 1) {
    return `${Math.round(numericHours * 60)}m`;
  }
  if (numericHours < 72) {
    return `${numericHours.toFixed(1)}h`;
  }
  return `${Math.round(numericHours / 24)}d`;
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => {
    const replacements = {
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    };
    return replacements[character];
  });
}

function showToast(message, isError = false) {
  el.toast.hidden = false;
  el.toast.textContent = message;
  el.toast.style.borderColor = isError ? "rgba(248,113,113,.45)" : "rgba(110,231,183,.35)";
  clearTimeout(showToast.timer);
  showToast.timer = setTimeout(() => {
    el.toast.hidden = true;
  }, 2400);
}

async function fetchJson(url, options = {}) {
  const response = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const body = await response.json();
  if (!response.ok) {
    throw new Error(body.detail || "Request failed.");
  }
  return body;
}

function currentSnapshot() {
  return state.snapshot;
}

function hydrateSelectOptions(markets) {
  const signature = markets.map((market) => market.ticker).join("|");
  if (signature === state.optionSignature) {
    return;
  }
  state.optionSignature = signature;
  const previousStrategy = el.strategyFocus.value;
  const previousOrder = el.orderTicker.value;
  const options = markets
    .map(
      (market) =>
        `<option value="${escapeHtml(market.ticker)}">${escapeHtml(market.ticker)} · ${escapeHtml(market.matchup)}</option>`
    )
    .join("");
  el.strategyFocus.innerHTML = options;
  el.orderTicker.innerHTML = options;
  el.strategyFocus.value = markets.some((market) => market.ticker === previousStrategy)
    ? previousStrategy
    : markets[0]?.ticker || "";
  el.orderTicker.value = markets.some((market) => market.ticker === previousOrder)
    ? previousOrder
    : state.selectedTicker || markets[0]?.ticker || "";
}

function hydrateControls(force = false) {
  const snapshot = currentSnapshot();
  if (!snapshot) return;
  const activeTag = document.activeElement?.tagName;
  const safeToHydrate = force || !["INPUT", "SELECT", "TEXTAREA"].includes(activeTag);
  if (!safeToHydrate) return;

  const strategy = snapshot.strategy;
  const risk = snapshot.risk;
  hydrateSelectOptions(snapshot.markets);
  el.strategyFocus.value = strategy.focusTicker;
  el.strategyOrderSize.value = strategy.orderSize;
  el.strategyEdge.value = strategy.edgeThresholdCents;
  el.strategyProfit.value = strategy.profitTargetCents;
  el.strategyCooldown.value = strategy.cooldownSeconds;
  el.strategyMaxOpen.value = strategy.maxOpenOrders;
  el.strategyEnabled.checked = strategy.enabled;
  el.riskMaxPosition.value = risk.maxPositionPerMarket;
  el.riskMaxGross.value = risk.maxGrossExposure;
  el.riskMaxLoss.value = risk.maxDailyLoss;
  el.riskKillSwitch.checked = risk.killSwitch;
  if (!state.selectedTicker) {
    state.selectedTicker = strategy.focusTicker;
  }
  el.orderTicker.value = state.selectedTicker;
  updateTicketPriceHint();
  state.controlsHydrated = true;
}

function renderSummary(snapshot) {
  const summary = snapshot.summary;
  const cards = [
    ["Net Liq", formatMoney(summary.paperBalance), "paper equity + open mark"],
    ["Realized", formatMoney(summary.realizedPnl), "closed paper PnL"],
    ["Unrealized", formatMoney(summary.unrealizedPnl), "current mark-to-mid"],
    ["Gross Exposure", formatMoney(summary.grossExposure), "YES-equivalent notional"],
    ["Open Orders", `${summary.openOrders}`, "resting orders on book"],
    ["Trades", `${summary.tradeCount}`, "fills captured in tape"],
  ];
  el.summaryGrid.innerHTML = cards
    .map(
      ([label, value, sub]) => `
        <div class="summary-card">
          <div class="summary-label">${label}</div>
          <div class="summary-value">${value}</div>
          <div class="summary-sub">${sub}</div>
        </div>
      `
    )
    .join("");
}

function renderWatchlist(snapshot) {
  const timestamps = snapshot.markets
    .map((market) => Date.parse(market.updatedAt))
    .filter((value) => Number.isFinite(value));
  const latestTimestamp = timestamps.length
    ? new Date(Math.max(...timestamps))
    : new Date(snapshot.summary.timestamp);
  el.marketTimestamp.textContent = `Feed ${latestTimestamp.toLocaleTimeString()}`;
  const rows = snapshot.markets
    .map((market) => {
      const activeClass = market.ticker === state.selectedTicker ? "active" : "";
      const edgeClass = market.edgeYesCents >= 0 ? "edge-up" : "edge-down";
      return `
        <tr class="${activeClass}" data-ticker="${escapeHtml(market.ticker)}">
          <td>
            <div class="market-title">${escapeHtml(market.title)}</div>
            <div class="market-meta">${escapeHtml(market.exchange)} · ${escapeHtml(market.matchup)}</div>
          </td>
          <td>${formatPercentFromUnit(market.bidYes)}</td>
          <td>${formatPercentFromUnit(market.askYes)}</td>
          <td>${formatPercentFromUnit(market.modelYes)}</td>
          <td><span class="chip ${edgeClass}">${formatSigned(market.edgeYesCents)}c</span></td>
          <td>${market.spreadCents.toFixed(1)}c</td>
          <td>
            <span class="chip priority">${escapeHtml(market.resolutionBucket || "unknown")}</span>
            <div class="market-meta">${escapeHtml(formatHoursToClose(market.hoursToClose))}</div>
          </td>
          <td><span class="chip live">${escapeHtml(market.status)}</span></td>
        </tr>
      `;
    })
    .join("");
  el.watchlistBody.innerHTML = rows || `<tr><td colspan="8">No markets loaded.</td></tr>`;
}

function renderFocusMarket(snapshot) {
  const market =
    snapshot.markets.find((item) => item.ticker === state.selectedTicker) || snapshot.focusMarket;
  if (!market) {
    el.focusExchange.textContent = "";
    el.focusMarketCard.innerHTML = `<div class="list-sub">No focus market loaded.</div>`;
    return;
  }
  state.selectedTicker = market.ticker;
  el.focusExchange.textContent = `${market.exchange} · ${market.clock}`;
  const kickerParts = [market.matchup, market.venue, market.score].filter(
    (part) => part && part !== "--"
  );
  el.focusMarketCard.innerHTML = `
    <div class="focus-header">
      <div>
        <div class="focus-title">${escapeHtml(market.title)}</div>
        <div class="focus-kicker">${escapeHtml(kickerParts.join(" · "))}</div>
      </div>
      <div class="focus-price">
        <span class="summary-label">Mid YES</span>
        <strong>${formatPercentFromUnit(market.midYes)}</strong>
        <div class="panel-meta">${escapeHtml(market.regime)}</div>
      </div>
    </div>
    <div class="focus-grid">
      <div class="mini-stat"><span>Bid / Ask</span><strong>${formatPercentFromUnit(market.bidYes)} / ${formatPercentFromUnit(market.askYes)}</strong></div>
      <div class="mini-stat"><span>Model / Fair</span><strong>${formatPercentFromUnit(market.modelYes)} / ${formatPercentFromUnit(market.fairYes)}</strong></div>
      <div class="mini-stat"><span>Edge</span><strong class="${market.edgeYesCents >= 0 ? "positive" : "negative"}">${formatSigned(market.edgeYesCents)}c</strong></div>
      <div class="mini-stat"><span>Spread</span><strong>${market.spreadCents.toFixed(1)}c</strong></div>
      <div class="mini-stat"><span>Momentum</span><strong>${formatSigned(market.momentum)}</strong></div>
      <div class="mini-stat"><span>Resolve</span><strong>${escapeHtml(market.resolutionBucket || "unknown")} · ${escapeHtml(formatHoursToClose(market.hoursToClose))}</strong></div>
      <div class="mini-stat"><span>Liquidity</span><strong>${market.liquidity}</strong></div>
      <div class="mini-stat"><span>Volume</span><strong>${market.volume}</strong></div>
      <div class="mini-stat"><span>Market Note</span><strong>${escapeHtml(market.notes)}</strong></div>
    </div>
  `;
}

function renderOrders(snapshot) {
  el.ordersBody.innerHTML =
    snapshot.openOrders
      .map(
        (order) => `
          <tr>
            <td>
              <div class="market-title">${escapeHtml(order.ticker)}</div>
              <div class="market-meta">${escapeHtml(order.side.toUpperCase())} ${escapeHtml(order.action.toUpperCase())} · ${escapeHtml(order.source)}</div>
            </td>
            <td>${formatPercentFromUnit(order.price)}</td>
            <td>${order.openQuantity}/${order.quantity}</td>
            <td>${escapeHtml(order.status)}</td>
            <td><button class="cancel-btn" data-cancel-order="${escapeHtml(order.orderId)}">Cancel</button></td>
          </tr>
        `
      )
      .join("") || `<tr><td colspan="5">No resting orders.</td></tr>`;
}

function renderPositions(snapshot) {
  el.positionsBody.innerHTML =
    snapshot.positions
      .map(
        (position) => `
          <tr>
            <td>
              <div class="market-title">${escapeHtml(position.ticker)}</div>
              <div class="market-meta">${escapeHtml(position.title)}</div>
            </td>
            <td>${escapeHtml(position.direction)}</td>
            <td>${position.quantity}</td>
            <td class="${position.unrealizedPnl >= 0 ? "positive" : "negative"}">${formatMoney(position.unrealizedPnl)}</td>
          </tr>
        `
      )
      .join("") || `<tr><td colspan="4">No active positions.</td></tr>`;
}

function renderList(container, items, formatter, emptyText) {
  container.innerHTML = items.length
    ? items.map(formatter).join("")
    : `<div class="list-item"><div class="list-sub">${emptyText}</div></div>`;
}

function renderBroker(snapshot) {
  el.adapterGrid.innerHTML = snapshot.broker.adapterStatuses
    .map(
      (adapter) => `
        <div class="adapter-card">
          <div class="adapter-top">
            <div>
              <div class="adapter-title">${escapeHtml(adapter.label)}</div>
              <div class="adapter-state">${escapeHtml(adapter.role)}</div>
            </div>
            <div class="adapter-state">${escapeHtml(adapter.state)}</div>
          </div>
          <div class="adapter-tags">
            ${adapter.capabilities.map((cap) => `<span class="adapter-tag">${escapeHtml(cap)}</span>`).join("")}
          </div>
          <div class="list-sub">${escapeHtml(adapter.notes.join(" "))}</div>
        </div>
      `
    )
    .join("");
}

function renderArb(snapshot) {
  const arb = snapshot.arb;
  el.arbCard.innerHTML = `
    <div class="arb-row">
      <div class="arb-head">
        <strong>${escapeHtml(arb.status)}</strong>
        <span class="arb-status">${escapeHtml(arb.executionMode.replaceAll("_", " "))}</span>
      </div>
      <div class="list-sub">${escapeHtml(arb.notes.join(" "))}</div>
    </div>
    ${arb.watchlist
      .map(
        (pair) => `
          <div class="arb-row">
            <div class="arb-head">
              <strong>${escapeHtml(pair.canonicalMarket)}</strong>
              <span class="arb-status">${escapeHtml(pair.status)}</span>
            </div>
            <div class="meta-inline">Primary: ${escapeHtml(pair.primaryTicker)}</div>
            <div class="meta-inline">Secondary: ${escapeHtml(pair.secondaryTicker)}</div>
          </div>
        `
      )
      .join("")}
  `;
}

function humanize(value) {
  return String(value || "hold").replaceAll("_", " ");
}

function renderStrategySignal(snapshot) {
  const signal = snapshot.diagnostics?.strategy;
  if (!signal) {
    el.strategySignalCard.innerHTML = `<div class="list-sub">Strategy diagnostics unavailable.</div>`;
    return;
  }
  const suggested = signal.suggestedOrder
    ? `${signal.suggestedOrder.action.toUpperCase()} ${signal.suggestedOrder.side.toUpperCase()} ${signal.suggestedOrder.quantity} @ ${formatPercentFromUnit(signal.suggestedOrder.price)}`
    : "No order";
  const signalClass = signal.signal === "hold" ? "neutral" : "positive";
  el.strategySignalCard.innerHTML = `
    <div class="signal-top">
      <div>
        <div class="summary-label">Signal Monitor</div>
        <div class="signal-title">${escapeHtml(humanize(signal.signal))}</div>
      </div>
      <span class="chip ${signalClass}">${escapeHtml(humanize(signal.status))}</span>
    </div>
    <div class="signal-grid">
      <div class="mini-stat"><span>Edge</span><strong class="${signal.edgeCents >= 0 ? "positive" : "negative"}">${formatSigned(signal.edgeCents)}c</strong></div>
      <div class="mini-stat"><span>Threshold</span><strong>${Number(signal.thresholdCents).toFixed(1)}c</strong></div>
      <div class="mini-stat"><span>Target P/L</span><strong>${formatSigned(signal.targetProgressCents)}c</strong></div>
      <div class="mini-stat"><span>Cooldown</span><strong>${signal.cooldownRemainingSeconds}s</strong></div>
    </div>
    <div class="signal-ticket">
      <span>${escapeHtml(signal.ticker)}</span>
      <strong>${escapeHtml(suggested)}</strong>
    </div>
    <div class="list-sub">${escapeHtml(signal.reason)} ${signal.positionQuantity ? `Position: ${escapeHtml(signal.positionDirection)} ${signal.positionQuantity}.` : ""}</div>
  `;
}

function meterRow(label, pct, detail) {
  const boundedPct = Math.max(0, Math.min(100, Number(pct || 0)));
  const tone = boundedPct >= 85 ? "danger" : boundedPct >= 65 ? "warn" : "ok";
  return `
    <div class="meter-row">
      <div class="meter-head">
        <span>${escapeHtml(label)}</span>
        <strong>${boundedPct.toFixed(1)}%</strong>
      </div>
      <div class="meter-track"><div class="meter-fill ${tone}" style="width: ${boundedPct}%"></div></div>
      <div class="list-sub">${escapeHtml(detail)}</div>
    </div>
  `;
}

function renderRiskMeter(snapshot) {
  const risk = snapshot.diagnostics?.risk;
  if (!risk) {
    el.riskMeter.innerHTML = "";
    return;
  }
  el.riskMeter.innerHTML = [
    meterRow("Gross exposure", risk.grossExposurePct, `${formatMoney(snapshot.summary.grossExposure)} used`),
    meterRow("Position cap", risk.maxPositionPct, `${risk.maxPositionUsed} contracts at widest point`),
    meterRow("Daily loss", risk.dailyLossPct, `${formatMoney(risk.dailyLossRemaining)} loss room`),
  ].join("");
}

function renderFills(snapshot) {
  renderList(
    el.fillsList,
    snapshot.fills,
    (fill) => `
      <div class="list-item">
        <div class="list-title">
          <strong>${escapeHtml(fill.ticker)}</strong>
          <span>${escapeHtml(fill.side.toUpperCase())} ${escapeHtml(fill.action.toUpperCase())} · ${fill.quantity}</span>
        </div>
        <div class="list-sub">${formatPercentFromUnit(fill.price)} · ${escapeHtml(fill.source)} · ${new Date(fill.createdAt).toLocaleTimeString()}</div>
      </div>
    `,
    "No fills yet."
  );
}

function renderLogs(snapshot) {
  renderList(
    el.logsList,
    snapshot.logs,
    (log) => `
      <div class="list-item">
        <div class="list-title">
          <strong>${escapeHtml(log.level.toUpperCase())}</strong>
          <span>${new Date(log.createdAt).toLocaleTimeString()}</span>
        </div>
        <div class="list-sub">${escapeHtml(log.message)}${log.context ? ` · ${escapeHtml(log.context)}` : ""}</div>
      </div>
    `,
    "No system events yet."
  );
}

function renderAll(snapshot) {
  hydrateSelectOptions(snapshot.markets);
  if (!snapshot.markets.some((market) => market.ticker === state.selectedTicker)) {
    state.selectedTicker = snapshot.focusMarket.ticker;
  }
  renderSummary(snapshot);
  renderWatchlist(snapshot);
  renderFocusMarket(snapshot);
  renderOrders(snapshot);
  renderPositions(snapshot);
  renderBroker(snapshot);
  renderArb(snapshot);
  renderStrategySignal(snapshot);
  renderRiskMeter(snapshot);
  renderFills(snapshot);
  renderLogs(snapshot);
  if (!state.controlsHydrated) {
    hydrateControls(true);
  }
  updateModeButtons(snapshot.mode);
  updateTicketPriceHint();
}

function updateModeButtons(mode) {
  el.paperModeBtn.classList.toggle("active", mode === "paper");
  el.liveModeBtn.classList.toggle("active", mode === "live_scaffold");
}

function updateTicketPriceHint() {
  const snapshot = currentSnapshot();
  if (!snapshot) return;
  const ticker = el.orderTicker.value || state.selectedTicker;
  const market = snapshot.markets.find((item) => item.ticker === ticker);
  if (!market) return;
  if (!document.activeElement || document.activeElement !== el.orderPrice) {
    const suggested =
      el.orderSide.value === "yes"
        ? el.orderAction.value === "buy"
          ? market.bidYes
          : market.askYes
        : el.orderAction.value === "buy"
        ? market.askNo
        : market.bidNo;
    el.orderPrice.value = suggested.toFixed(2);
  }
}

async function applyMode(mode) {
  const snapshot = await fetchJson("/api/mode", {
    method: "POST",
    body: JSON.stringify({ mode }),
  });
  state.snapshot = snapshot;
  renderAll(snapshot);
  showToast(`Mode set to ${mode === "paper" ? "paper" : "live scaffold"}.`);
}

async function refreshMarkets() {
  try {
    const snapshot = await fetchJson("/api/markets/refresh", { method: "POST" });
    state.snapshot = snapshot;
    renderAll(snapshot);
    showToast("Market list refreshed.");
  } catch (error) {
    showToast(error.message, true);
  }
}

async function initialize() {
  const snapshot = await fetchJson("/api/state");
  state.snapshot = snapshot;
  state.selectedTicker = snapshot.focusMarket.ticker;
  renderAll(snapshot);
  connectSocket();
}

function connectSocket() {
  const protocol = window.location.protocol === "https:" ? "wss" : "ws";
  const socket = new WebSocket(`${protocol}://${window.location.host}/ws`);
  state.socket = socket;
  socket.onmessage = (event) => {
    const message = JSON.parse(event.data);
    if (message.type === "snapshot") {
      state.snapshot = message.payload;
      renderAll(message.payload);
    }
  };
  socket.onopen = () => {
    socket.send("ping");
  };
  socket.onclose = () => {
    window.setTimeout(connectSocket, 1500);
  };
}

el.watchlistBody.addEventListener("click", (event) => {
  const row = event.target.closest("tr[data-ticker]");
  if (!row) return;
  state.selectedTicker = row.dataset.ticker;
  renderAll(currentSnapshot());
  el.orderTicker.value = state.selectedTicker;
  updateTicketPriceHint();
});

el.ordersBody.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-cancel-order]");
  if (!button) return;
  const orderId = button.getAttribute("data-cancel-order");
  try {
    await fetchJson(`/api/orders/${orderId}/cancel`, { method: "POST" });
    showToast("Order canceled.");
  } catch (error) {
    showToast(error.message, true);
  }
});

el.strategyForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const snapshot = await fetchJson("/api/strategy", {
      method: "POST",
      body: JSON.stringify({
        enabled: el.strategyEnabled.checked,
        focusTicker: el.strategyFocus.value,
        orderSize: Number(el.strategyOrderSize.value),
        edgeThresholdCents: Number(el.strategyEdge.value),
        profitTargetCents: Number(el.strategyProfit.value),
        cooldownSeconds: Number(el.strategyCooldown.value),
        maxOpenOrders: Number(el.strategyMaxOpen.value),
      }),
    });
    state.snapshot = snapshot;
    state.selectedTicker = snapshot.strategy.focusTicker;
    renderAll(snapshot);
    showToast("Strategy settings updated.");
  } catch (error) {
    showToast(error.message, true);
  }
});

el.riskForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const snapshot = await fetchJson("/api/risk", {
      method: "POST",
      body: JSON.stringify({
        maxPositionPerMarket: Number(el.riskMaxPosition.value),
        maxGrossExposure: Number(el.riskMaxGross.value),
        maxDailyLoss: Number(el.riskMaxLoss.value),
        killSwitch: el.riskKillSwitch.checked,
      }),
    });
    state.snapshot = snapshot;
    renderAll(snapshot);
    showToast("Risk controls updated.");
  } catch (error) {
    showToast(error.message, true);
  }
});

el.orderForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const order = await fetchJson("/api/order", {
      method: "POST",
      body: JSON.stringify({
        ticker: el.orderTicker.value,
        side: el.orderSide.value,
        action: el.orderAction.value,
        price: Number(el.orderPrice.value),
        quantity: Number(el.orderQuantity.value),
        postOnly: el.orderPostOnly.checked,
      }),
    });
    showToast(`Order ${order.status}.`);
  } catch (error) {
    showToast(error.message, true);
  }
});

[el.orderTicker, el.orderSide, el.orderAction].forEach((node) =>
  node.addEventListener("change", updateTicketPriceHint)
);

el.paperModeBtn.addEventListener("click", () => applyMode("paper"));
el.liveModeBtn.addEventListener("click", () => applyMode("live_scaffold"));
el.refreshMarketsBtn.addEventListener("click", refreshMarkets);

el.resetPaperBtn.addEventListener("click", async () => {
  try {
    const snapshot = await fetchJson("/api/reset", { method: "POST" });
    state.snapshot = snapshot;
    state.selectedTicker = snapshot.strategy.focusTicker;
    state.controlsHydrated = false;
    renderAll(snapshot);
    showToast("Paper book reset.");
  } catch (error) {
    showToast(error.message, true);
  }
});

el.emergencyStopBtn.addEventListener("click", async () => {
  try {
    const snapshot = await fetchJson("/api/emergency-stop", { method: "POST" });
    state.snapshot = snapshot;
    renderAll(snapshot);
    showToast("Emergency stop engaged.", true);
  } catch (error) {
    showToast(error.message, true);
  }
});

initialize().catch((error) => {
  showToast(error.message, true);
});
