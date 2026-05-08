const state = {
  snapshot: null,
  selectedTicker: null,
  socket: null,
  controlsHydrated: false,
  optionSignature: "",
  marketFilter: "all",
  marketSearch: "",
  marketMenuOpen: false,
  marketSort: "priority",
  uiMode: window.localStorage.getItem("kalshiScalpxrUiMode") || "beginner",
  activeDeskView: "terminal",
  simpleSide: "yes",
  simpleAction: "buy",
  simpleQuantity: 1,
  favorites: new Set(JSON.parse(window.localStorage.getItem("kalshiScalpxrFavorites") || "[]")),
  pendingSimpleOrder: null,
  terminalGameKey: "",
  terminalSearch: "",
  terminalLeague: "all",
  terminalVenue: "all",
  terminalMap: "all",
  terminalDuplicateMode: "all",
  terminalType: "all",
  terminalStatus: "all",
  terminalSignal: "all",
  terminalTime: "all",
  terminalSort: "volume",
  terminalMinVolume: "",
  terminalMaxSpread: "",
  terminalOptionSignature: "",
  terminalSavedPreset: JSON.parse(window.localStorage.getItem("kalshiScalpxrTerminalPreset") || "null"),
};

const el = {
  summaryGrid: document.getElementById("summary-grid"),
  watchlistBody: document.getElementById("watchlist-body"),
  marketTimestamp: document.getElementById("market-timestamp"),
  refreshMarketsBtn: document.getElementById("refresh-markets-btn"),
  focusMarketCard: document.getElementById("focus-market-card"),
  marketPicker: document.getElementById("market-picker"),
  marketSearch: document.getElementById("market-search"),
  marketMenuToggle: document.getElementById("market-menu-toggle"),
  marketMenuSelected: document.getElementById("market-menu-selected"),
  marketMenuSelectedMeta: document.getElementById("market-menu-selected-meta"),
  marketMenu: document.getElementById("market-menu"),
  marketMenuList: document.getElementById("market-menu-list"),
  marketFilterTabs: document.getElementById("market-filter-tabs"),
  marketPresetTabs: document.getElementById("market-preset-tabs"),
  marketFilterSummary: document.getElementById("market-filter-summary"),
  marketSortTabs: document.getElementById("market-sort-tabs"),
  uiModeToggle: document.getElementById("ui-mode-toggle"),
  simpleMarketWindow: document.getElementById("simple-market-window"),
  simpleMarketList: document.getElementById("simple-market-list"),
  marketExplainer: document.getElementById("market-explainer"),
  favoritesList: document.getElementById("favorites-list"),
  alertList: document.getElementById("alert-list"),
  liveScalpCard: document.getElementById("live-scalp-card"),
  whySignalCard: document.getElementById("why-signal-card"),
  sourceStackCard: document.getElementById("source-stack-card"),
  modelLabCard: document.getElementById("model-lab-card"),
  volumeLeadersList: document.getElementById("volume-leaders-list"),
  arbMapSummary: document.getElementById("arb-map-summary"),
  arbMapList: document.getElementById("arb-map-list"),
  actionBoardSummary: document.getElementById("action-board-summary"),
  ordersSummary: document.getElementById("orders-summary"),
  deskTabs: document.getElementById("desk-tabs"),
  viewPanels: document.querySelectorAll("[data-view-panel]"),
  terminalSummary: document.getElementById("terminal-summary"),
  duplicateMarketToggle: document.getElementById("duplicate-market-toggle"),
  terminalSavePresetBtn: document.getElementById("terminal-save-preset-btn"),
  terminalLoadPresetBtn: document.getElementById("terminal-load-preset-btn"),
  terminalResetBtn: document.getElementById("terminal-reset-btn"),
  terminalRefreshBtn: document.getElementById("terminal-refresh-btn"),
  terminalSearch: document.getElementById("terminal-search"),
  terminalLeagueFilter: document.getElementById("terminal-league-filter"),
  terminalVenueFilter: document.getElementById("terminal-venue-filter"),
  terminalMapFilter: document.getElementById("terminal-map-filter"),
  terminalTypeFilter: document.getElementById("terminal-type-filter"),
  terminalStatusFilter: document.getElementById("terminal-status-filter"),
  terminalSignalFilter: document.getElementById("terminal-signal-filter"),
  terminalTimeFilter: document.getElementById("terminal-time-filter"),
  terminalSort: document.getElementById("terminal-sort"),
  terminalMinVolume: document.getElementById("terminal-min-volume"),
  terminalMaxSpread: document.getElementById("terminal-max-spread"),
  terminalQuickFilters: document.getElementById("terminal-quick-filters"),
  terminalMetrics: document.getElementById("terminal-metrics"),
  terminalGameCount: document.getElementById("terminal-game-count"),
  terminalGameList: document.getElementById("terminal-game-list"),
  terminalSelectedTitle: document.getElementById("terminal-selected-title"),
  terminalMarketCount: document.getElementById("terminal-market-count"),
  terminalMarketList: document.getElementById("terminal-market-list"),
  activeBetsList: document.getElementById("active-bets-list"),
  timingList: document.getElementById("timing-list"),
  ordersBody: document.getElementById("orders-body"),
  positionsBody: document.getElementById("positions-body"),
  fillsList: document.getElementById("fills-list"),
  logsList: document.getElementById("logs-list"),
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
  tradeReviewModal: document.getElementById("trade-review-modal"),
  tradeReviewBody: document.getElementById("trade-review-body"),
  tradeReviewConfirm: document.getElementById("trade-review-confirm"),
  tradeReviewCancel: document.getElementById("trade-review-cancel"),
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

function formatPercentValue(value) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) {
    return "--";
  }
  return `${Number(value).toFixed(1)}%`;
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

function ordinal(value) {
  const number = Number(value || 0);
  const suffix = number % 100 >= 11 && number % 100 <= 13 ? "th" : { 1: "st", 2: "nd", 3: "rd" }[number % 10] || "th";
  return number ? `${number}${suffix}` : "--";
}

function formatLiveGameClock(game) {
  const league = String(game?.league || "").toUpperCase();
  const period = game?.period || "--";
  const minutes = Math.max(0, Math.round(Number(game?.clockSeconds || 0) / 60));
  if (league === "MLB") {
    return `${ordinal(period)} inning`;
  }
  if (league === "NHL") {
    return `P${period} · ${minutes}m`;
  }
  if (league === "NCAAB") {
    return `H${period} · ${minutes}m`;
  }
  return `Q${period} · ${minutes}m`;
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

function normalizeText(value) {
  return String(value ?? "").replace(/\s+/g, " ").trim();
}

function normalizeKey(value) {
  return normalizeText(value).toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
}

function compactText(value, maxLength = 82) {
  const text = normalizeText(value);
  if (text.length <= maxLength) {
    return text;
  }
  return `${text.slice(0, Math.max(0, maxLength - 3)).trim()}...`;
}

function marketFamilyLabel(market) {
  return compactText(market.matchup || market.title || market.ticker, 72);
}

function marketOutcome(market) {
  const outcome = normalizeText(market.outcome || market.score || "");
  if (!outcome || outcome === "--" || /^\d+\s*-\s*\d+$/.test(outcome)) {
    return "";
  }
  return compactText(outcome, 46);
}

function marketDisplayTitle(market) {
  const title = compactText(market.title || market.ticker, 94);
  const outcome = marketOutcome(market);
  if (outcome && !normalizeKey(title).includes(normalizeKey(outcome))) {
    return compactText(`${title}: ${outcome}`, 104);
  }
  return title;
}

function marketTypeLabel(value) {
  const labels = {
    sports_game: "Sports game",
    player_prop: "Player prop",
    crypto: "Crypto",
    weather: "Weather",
    macro: "Macro",
    general: "General",
  };
  return labels[value] || compactText(String(value || "General").replaceAll("_", " "), 28);
}

function venueLabel(value) {
  const key = String(value || "").toLowerCase();
  if (key === "kalshi") return "Kalshi";
  if (key === "polymarket") return "Polymarket";
  if (key === "pm") return "Polymarket";
  return compactText(value || "Venue", 18);
}

function venueClass(value) {
  const key = String(value || "").toLowerCase();
  if (key === "kalshi") return "venue-kalshi";
  if (key === "polymarket") return "venue-polymarket";
  return "venue-other";
}

function venueBadge(value, extraClass = "") {
  return `<span class="venue-badge ${venueClass(value)} ${extraClass}">${escapeHtml(venueLabel(value))}</span>`;
}

function marketMetaLine(market) {
  const family = marketFamilyLabel(market);
  const titleKey = normalizeKey(market.title);
  const familyKey = normalizeKey(family);
  return [market.ticker, titleKey && familyKey !== titleKey ? family : ""].filter(Boolean).join(" · ");
}

function compactMarketNote(market) {
  const notes = normalizeText(market.notes || "");
  if (notes.startsWith("Public Kalshi open market feed.")) {
    return `${market.regime || "Public Kalshi feed"} · ${market.resolutionBucket || "unknown"} window`;
  }
  return compactText(notes, 110);
}

function groupMarkets(markets) {
  const groups = [];
  const byKey = new Map();
  markets.forEach((market) => {
    const label = marketFamilyLabel(market);
    const key = normalizeKey(market.matchup || market.title || market.ticker) || market.ticker;
    if (!byKey.has(key)) {
      const group = { key, label, markets: [] };
      byKey.set(key, group);
      groups.push(group);
    }
    byKey.get(key).markets.push(market);
  });
  return groups;
}

function marketOptionLabel(market, groupSize = 1) {
  const outcome = marketOutcome(market);
  if (groupSize > 1 && outcome) {
    return outcome;
  }
  return marketDisplayTitle(market);
}

function buildGroupedOptions(markets) {
  return groupMarkets(markets)
    .map((group) => {
      const options = group.markets
        .map(
          (market) =>
            `<option value="${escapeHtml(market.ticker)}">${escapeHtml(
              marketOptionLabel(market, group.markets.length)
            )}</option>`
        )
        .join("");
      if (group.markets.length === 1) {
        return options;
      }
      return `<optgroup label="${escapeHtml(group.label)}">${options}</optgroup>`;
    })
    .join("");
}

function uniqueByMarketFamily(items, limit = 6) {
  const seen = new Set();
  const unique = [];
  items.forEach((item) => {
    const key = normalizeKey(item.matchup || item.title || item.ticker);
    if (seen.has(key)) {
      return;
    }
    seen.add(key);
    unique.push(item);
  });
  return unique.slice(0, limit);
}

function marketSearchText(market) {
  return normalizeKey(
    [
      market.ticker,
      market.title,
      market.matchup,
      market.outcome,
      market.notes,
      market.exchange,
      market.venueKey,
      market.sport,
      market.league,
      market.regime,
      market.resolutionBucket,
      market.canonicalId,
    ]
      .filter(Boolean)
      .join(" ")
  );
}

function filterSets(snapshot) {
  const arbTickers = new Set();
  const bothVenueTickers = new Set();
  const addFuzzyPairTickers = (canonicalId = "") => {
    if (!String(canonicalId).startsWith("fuzzy::")) return;
    String(canonicalId)
      .replace("fuzzy::", "")
      .split("::")
      .filter(Boolean)
      .forEach((ticker) => bothVenueTickers.add(ticker));
  };
  (snapshot.arb?.watchlist || []).forEach((item) => {
    if (item.primaryTicker) arbTickers.add(item.primaryTicker);
    const venues = item.venues || [];
    if (venues.includes("kalshi") && venues.includes("polymarket")) {
      addFuzzyPairTickers(item.canonicalId);
      (snapshot.markets || [])
        .filter((market) => market.canonicalId === item.canonicalId || market.arbGroup === item.settlementKey || market.ticker === item.primaryTicker)
        .forEach((market) => bothVenueTickers.add(market.ticker));
      if (item.primaryTicker) bothVenueTickers.add(item.primaryTicker);
    }
  });
  (snapshot.arb?.opportunities || []).forEach((item) => {
    addFuzzyPairTickers(item.canonicalId);
    if (item.buyTicker) arbTickers.add(item.buyTicker);
    if (item.sellTicker) arbTickers.add(item.sellTicker);
    if (item.buyTicker) bothVenueTickers.add(item.buyTicker);
    if (item.sellTicker) bothVenueTickers.add(item.sellTicker);
  });
  (snapshot.markets || []).forEach((market) => {
    if (market.hasCrossVenue || market.consensus?.hasCrossVenue) {
      bothVenueTickers.add(market.ticker);
      arbTickers.add(market.ticker);
    }
  });
  return {
    ready: new Set(
      (snapshot.scalpingSuggestions || [])
        .filter((item) => item.tone === "ready")
        .map((item) => item.ticker)
    ),
    positions: new Set((snapshot.positions || []).map((position) => position.ticker)),
    arb: arbTickers,
    both: bothVenueTickers,
  };
}

function isBasketballMarket(market) {
  const ticker = String(market.ticker || "");
  const text = marketSearchText(market);
  return ticker.includes("KXNBAGAME") || text.includes("nba") || text.includes("basketball");
}

function isHockeyMarket(market) {
  const ticker = String(market.ticker || "");
  const text = marketSearchText(market);
  return ticker.includes("KXNHLGAME") || text.includes("nhl") || text.includes("hockey");
}

function isCategoryMarket(market, category, keywords = []) {
  const sport = normalizeKey(market.sport || "");
  const league = normalizeKey(market.league || "");
  const text = marketSearchText(market);
  return (
    sport.includes(category) ||
    league.includes(category) ||
    keywords.some((keyword) => text.includes(keyword))
  );
}

function matchesMarketFilter(market, filter, snapshot) {
  const sets = filterSets(snapshot);
  if (filter === "sports") return isCategoryMarket(market, "sports", ["nba", "nhl", "mlb", "nfl", "wnba", "ucl", "basketball", "hockey", "football", "baseball", "soccer", "tennis", "golf", "mma"]);
  if (filter === "nba") return isBasketballMarket(market);
  if (filter === "nhl") return isHockeyMarket(market);
  if (filter === "finance") return isCategoryMarket(market, "finance", ["stock", "nasdaq", "s p", "dow", "earnings", "fed", "inflation", "cpi", "gdp"]);
  if (filter === "crypto") return isCategoryMarket(market, "crypto", ["bitcoin", "btc", "ethereum", "eth", "solana", "doge"]);
  if (filter === "politics") return isCategoryMarket(market, "politics", ["election", "senate", "congress", "president", "republican", "democrat"]);
  if (filter === "near") return Number(market.hoursToClose) <= 48;
  if (filter === "volume") return Number(market.volume || 0) > 0;
  if (filter === "ready") return sets.ready.has(market.ticker);
  if (filter === "positions") return sets.positions.has(market.ticker);
  if (filter === "kalshi") return market.venueKey === "kalshi";
  if (filter === "polymarket") return market.venueKey === "polymarket";
  if (filter === "both") return sets.both.has(market.ticker);
  if (filter === "arb") return sets.arb.has(market.ticker);
  if (filter === "favorites") return state.favorites.has(market.ticker);
  if (filter === "tight") return Number(market.spreadCents || 99) <= 2.5;
  return true;
}

function matchesMarketSearch(market, query) {
  const tokens = normalizeKey(query).split(" ").filter(Boolean);
  if (!tokens.length) return true;
  const text = marketSearchText(market);
  return tokens.every((token) => text.includes(token));
}

function filteredMarkets(snapshot, includeSearch = true) {
  const query = includeSearch ? state.marketSearch : "";
  return (snapshot.markets || []).filter(
    (market) =>
      matchesMarketFilter(market, state.marketFilter, snapshot) && matchesMarketSearch(market, query)
  );
}

function sortedMarkets(markets) {
  const sorters = {
    volume: (market) => [Number(market.volume || 0), Number(market.volume24h || 0), Number(market.priorityScore || 0)],
    edge: (market) => [Math.abs(Number(market.edgeYesCents || 0)), Number(market.volume || 0), Number(market.priorityScore || 0)],
    soon: (market) => [-(Number.isFinite(Number(market.hoursToClose)) ? Number(market.hoursToClose) : 100000), Number(market.volume || 0)],
    priority: (market) => [Number(market.priorityScore || 0), Number(market.volume || 0), Number(market.liquidity || 0)],
  };
  const sorter = sorters[state.marketSort] || sorters.priority;
  return [...markets].sort((a, b) => {
    const left = sorter(a);
    const right = sorter(b);
    for (let index = 0; index < left.length; index += 1) {
      if (right[index] !== left[index]) {
        return right[index] - left[index];
      }
    }
    return String(a.ticker).localeCompare(String(b.ticker));
  });
}

function marketPickerMarkets(snapshot) {
  const markets = sortedMarkets(filteredMarkets(snapshot));
  const selectedMarket = (snapshot.markets || []).find((market) => market.ticker === state.selectedTicker);
  if (selectedMarket && !markets.some((market) => market.ticker === selectedMarket.ticker)) {
    return [selectedMarket, ...markets];
  }
  return markets;
}

function terminalGameKey(market) {
  return normalizeKey(market.arbGroup || market.matchup || market.title || market.canonicalId || market.ticker) || market.ticker;
}

function terminalMatchesTime(market) {
  const hours = Number(market.hoursToClose);
  if (state.terminalTime === "live_ending") return market.status === "LIVE" && Number.isFinite(hours) && hours <= 0.75;
  if (state.terminalTime === "live_now") return market.status === "LIVE";
  if (state.terminalTime === "thirty_minutes") return Number.isFinite(hours) && hours <= 0.5;
  if (state.terminalTime === "two_hours") return Number.isFinite(hours) && hours <= 2;
  if (state.terminalTime === "six_hours") return Number.isFinite(hours) && hours <= 6;
  if (state.terminalTime === "day") return Number.isFinite(hours) && hours <= 24;
  if (state.terminalTime === "week") return Number.isFinite(hours) && hours <= 168;
  if (state.terminalTime === "far") return !Number.isFinite(hours) || hours > 168;
  return true;
}

function terminalMatchesMap(market, snapshot) {
  const sets = filterSets(snapshot);
  if (state.terminalDuplicateMode === "both" && !sets.both.has(market.ticker)) {
    return false;
  }
  if (state.terminalMap === "both") return sets.both.has(market.ticker);
  if (state.terminalMap === "single") return !sets.both.has(market.ticker);
  if (state.terminalMap === "kalshi_only") return market.venueKey === "kalshi" && !sets.both.has(market.ticker);
  if (state.terminalMap === "polymarket_only") return market.venueKey === "polymarket" && !sets.both.has(market.ticker);
  return true;
}

function terminalMatchesSignal(market, snapshot) {
  const sets = filterSets(snapshot);
  if (state.terminalSignal === "ready") return market.scalpSignal?.tone === "ready";
  if (state.terminalSignal === "live") return Boolean(market.scalpSignal?.hasLiveGame);
  if (state.terminalSignal === "edge") return Math.abs(Number(market.edgeYesCents || 0)) >= 3;
  if (state.terminalSignal === "tight") return Number(market.spreadCents || 99) <= 2.5;
  if (state.terminalSignal === "arb") return sets.arb.has(market.ticker);
  if (state.terminalSignal === "both") return sets.both.has(market.ticker);
  if (state.terminalSignal === "consensus") return Math.abs(Number(market.consensusEdgeCents || market.consensus?.edgeToConsensusCents || 0)) >= 2;
  if (state.terminalSignal === "favorites") return state.favorites.has(market.ticker);
  return true;
}

function terminalMatchesFilters(market, snapshot) {
  const minVolume = Number(state.terminalMinVolume);
  const maxSpread = Number(state.terminalMaxSpread);
  const marketType = market.marketType || "general";
  return (
    matchesMarketSearch(market, state.terminalSearch) &&
    (state.terminalLeague === "all" || String(market.league || "Unknown") === state.terminalLeague) &&
    (state.terminalVenue === "all" || String(market.venueKey || market.exchange || "unknown") === state.terminalVenue) &&
    terminalMatchesMap(market, snapshot) &&
    (state.terminalType === "all" || marketType === state.terminalType) &&
    (state.terminalStatus === "all" || String(market.status || "unknown") === state.terminalStatus) &&
    (!Number.isFinite(minVolume) || minVolume <= 0 || Number(market.volume || 0) >= minVolume) &&
    (!Number.isFinite(maxSpread) || maxSpread <= 0 || Number(market.spreadCents || 0) <= maxSpread) &&
    terminalMatchesTime(market) &&
    terminalMatchesSignal(market, snapshot)
  );
}

function terminalMarkets(snapshot) {
  return (snapshot.markets || []).filter((market) => terminalMatchesFilters(market, snapshot));
}

function terminalMarketSortValue(market) {
  if (state.terminalSort === "soon") return -(Number.isFinite(Number(market.hoursToClose)) ? Number(market.hoursToClose) : 100000);
  if (state.terminalSort === "edge") return Math.abs(Number(market.edgeYesCents || 0));
  if (state.terminalSort === "capture") return Number(market.captureCents || -999);
  if (state.terminalSort === "spread") return -Number(market.spreadCents || 99);
  return Number(market.volume || 0) + Number(market.volume24h || 0) * 0.2;
}

function sortTerminalMarkets(markets) {
  return [...markets].sort(
    (a, b) =>
      terminalMarketSortValue(b) - terminalMarketSortValue(a) ||
      Number(b.priorityScore || 0) - Number(a.priorityScore || 0) ||
      String(a.ticker).localeCompare(String(b.ticker))
  );
}

function buildTerminalGroups(markets) {
  const byKey = new Map();
  markets.forEach((market) => {
    const key = terminalGameKey(market);
    if (!byKey.has(key)) {
      byKey.set(key, {
        key,
        label: marketFamilyLabel(market),
        markets: [],
        venues: new Set(),
        leagues: new Set(),
        sports: new Set(),
        statuses: new Set(),
      });
    }
    const group = byKey.get(key);
    group.markets.push(market);
    if (market.venueKey || market.exchange) group.venues.add(market.venueKey || market.exchange);
    if (market.league) group.leagues.add(market.league);
    if (market.sport) group.sports.add(market.sport);
    if (market.status) group.statuses.add(market.status);
  });
  return [...byKey.values()]
    .map((group) => {
      const sorted = sortTerminalMarkets(group.markets);
      const hours = sorted
        .map((market) => Number(market.hoursToClose))
        .filter((value) => Number.isFinite(value));
      const spreadValues = sorted.map((market) => Number(market.spreadCents || 0)).filter((value) => Number.isFinite(value));
      return {
        ...group,
        markets: sorted,
        topMarket: sorted[0],
        volume: sorted.reduce((sum, market) => sum + Number(market.volume || 0), 0),
        readyCount: sorted.filter((market) => market.scalpSignal?.tone === "ready").length,
        liveCount: sorted.filter((market) => market.scalpSignal?.hasLiveGame).length,
        bestEdge: sorted.reduce((max, market) => Math.max(max, Math.abs(Number(market.edgeYesCents || 0))), 0),
        bestCapture: sorted.reduce((max, market) => Math.max(max, Number(market.captureCents || -999)), -999),
        minHours: hours.length ? Math.min(...hours) : null,
        avgSpread: spreadValues.length ? spreadValues.reduce((sum, value) => sum + value, 0) / spreadValues.length : 0,
      };
    })
    .sort((a, b) => {
      const values = {
        volume: [b.volume - a.volume, b.markets.length - a.markets.length],
        soon: [Number(a.minHours ?? 100000) - Number(b.minHours ?? 100000), b.volume - a.volume],
        edge: [b.bestEdge - a.bestEdge, b.volume - a.volume],
        capture: [b.bestCapture - a.bestCapture, b.volume - a.volume],
        spread: [a.avgSpread - b.avgSpread, b.volume - a.volume],
      }[state.terminalSort] || [b.volume - a.volume];
      for (const value of values) {
        if (value !== 0) return value;
      }
      return a.label.localeCompare(b.label);
    });
}

function terminalGroups(snapshot) {
  return buildTerminalGroups(terminalMarkets(snapshot));
}

function terminalSelectedGroup(groups) {
  if (!groups.length) return null;
  const current = groups.find((group) => group.key === state.terminalGameKey);
  if (current) return current;
  const next = groups[0];
  state.terminalGameKey = next.key;
  return next;
}

function selectOptionsFromMarkets(markets, getter, allLabel, formatter = (value) => value) {
  const values = [...new Set(markets.map(getter).filter(Boolean).map(String))].sort((a, b) => a.localeCompare(b));
  return [
    `<option value="all">${escapeHtml(allLabel)}</option>`,
    ...values.map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(formatter(value))}</option>`),
  ].join("");
}

function renderTerminalFilterOptions(snapshot) {
  const markets = snapshot.markets || [];
  const signature = markets
    .map((market) => [market.league, market.venueKey, market.marketType, market.status].join(":"))
    .join("|");
  if (signature !== state.terminalOptionSignature) {
    state.terminalOptionSignature = signature;
    el.terminalLeagueFilter.innerHTML = selectOptionsFromMarkets(markets, (market) => market.league || "Unknown", "All leagues");
  el.terminalVenueFilter.innerHTML = selectOptionsFromMarkets(markets, (market) => market.venueKey || market.exchange || "unknown", "All venues", venueLabel);
    el.terminalTypeFilter.innerHTML = selectOptionsFromMarkets(markets, (market) => market.marketType || "general", "All types", marketTypeLabel);
    el.terminalStatusFilter.innerHTML = selectOptionsFromMarkets(markets, (market) => market.status || "unknown", "All statuses");
  }
  el.terminalLeagueFilter.value = state.terminalLeague;
  el.terminalVenueFilter.value = state.terminalVenue;
  el.terminalMapFilter.value = state.terminalMap;
  el.terminalTypeFilter.value = state.terminalType;
  el.terminalStatusFilter.value = state.terminalStatus;
  el.terminalSignalFilter.value = state.terminalSignal;
  el.terminalTimeFilter.value = state.terminalTime;
  el.terminalSort.value = state.terminalSort;
  el.duplicateMarketToggle.querySelectorAll("[data-duplicate-mode]").forEach((button) => {
    button.classList.toggle("active", button.dataset.duplicateMode === state.terminalDuplicateMode);
  });
  if (document.activeElement !== el.terminalSearch) el.terminalSearch.value = state.terminalSearch;
  if (document.activeElement !== el.terminalMinVolume) el.terminalMinVolume.value = state.terminalMinVolume;
  if (document.activeElement !== el.terminalMaxSpread) el.terminalMaxSpread.value = state.terminalMaxSpread;
}

function renderMarketControls(snapshot) {
  const markets = snapshot.markets || [];
  const visibleMarkets = filteredMarkets(snapshot);
  const selectedMarket = markets.find((market) => market.ticker === state.selectedTicker) || snapshot.focusMarket;
  const counts = {};
  el.marketFilterTabs.querySelectorAll("[data-market-filter]").forEach((button) => {
    const filter = button.dataset.marketFilter;
    counts[filter] = markets.filter((market) => matchesMarketFilter(market, filter, snapshot)).length;
  });
  el.marketFilterTabs.querySelectorAll("[data-market-filter]").forEach((button) => {
    const filter = button.dataset.marketFilter;
    button.classList.toggle("active", filter === state.marketFilter);
    const countNode = button.querySelector("strong");
    if (countNode) {
      countNode.textContent = counts[filter] || 0;
    }
  });
  if (document.activeElement !== el.marketSearch) {
    el.marketSearch.value = state.marketSearch;
  }
  const query = normalizeText(state.marketSearch);
  const filterLabels = {
    all: "markets",
    sports: "sports markets",
    nba: "NBA markets",
    nhl: "NHL markets",
    finance: "finance markets",
    crypto: "crypto markets",
    politics: "politics markets",
    near: "near-term markets",
    volume: "markets with volume",
    ready: "ready setups",
    positions: "held markets",
    favorites: "favorite markets",
    tight: "tight-spread markets",
    kalshi: "Kalshi markets",
    polymarket: "Polymarket markets",
    both: "Kalshi + Polymarket mapped markets",
    arb: "arb-mapped markets",
  };
  const filterText = filterLabels[state.marketFilter] || "markets";
  el.marketFilterSummary.textContent = `${visibleMarkets.length} of ${markets.length} ${filterText}${
    query ? ` matching "${query}"` : ""
  }`;
  if (selectedMarket) {
    el.marketMenuSelected.textContent = marketDisplayTitle(selectedMarket);
    el.marketMenuSelectedMeta.textContent = [
      marketOutcome(selectedMarket),
      selectedMarket.exchange,
      selectedMarket.ticker,
      `${formatPercentFromUnit(selectedMarket.bidYes)} / ${formatPercentFromUnit(selectedMarket.askYes)}`,
      formatHoursToClose(selectedMarket.hoursToClose),
    ]
      .filter(Boolean)
      .join(" · ");
  }
  el.marketMenuToggle.setAttribute("aria-expanded", String(state.marketMenuOpen));
  el.marketSortTabs.querySelectorAll("[data-market-sort]").forEach((button) => {
    button.classList.toggle("active", button.dataset.marketSort === state.marketSort);
  });
}

function renderTerminal(snapshot) {
  renderTerminalFilterOptions(snapshot);
  const markets = terminalMarkets(snapshot);
  const groups = terminalGroups(snapshot);
  const selectedGroup = terminalSelectedGroup(groups);
  const totalVolume = markets.reduce((sum, market) => sum + Number(market.volume || 0), 0);
  const readyCount = markets.filter((market) => market.scalpSignal?.tone === "ready").length;
  const liveCount = markets.filter((market) => market.scalpSignal?.hasLiveGame).length;
  const tightCount = markets.filter((market) => Number(market.spreadCents || 99) <= 2.5).length;
  const sets = filterSets(snapshot);
  const bothVenueCount = markets.filter((market) => sets.both.has(market.ticker) || market.hasCrossVenue || market.consensus?.hasCrossVenue).length;
  const consensusGapCount = markets.filter((market) => Math.abs(Number(market.consensusEdgeCents || market.consensus?.edgeToConsensusCents || 0)) >= 2).length;
  const sortLabels = {
    volume: "volume",
    soon: "soonest resolve",
    edge: "edge",
    capture: "capture",
    spread: "tightest spread",
  };
  const duplicateLabel = state.terminalDuplicateMode === "both" ? "duplicates only" : "all markets";
  el.terminalSummary.textContent = `${markets.length} of ${(snapshot.markets || []).length} markets across ${groups.length} games/events · ${duplicateLabel} · sorted by ${sortLabels[state.terminalSort] || "volume"}`;
  el.terminalMetrics.innerHTML = [
    ["Markets", markets.length.toLocaleString(), "matching filters"],
    ["Games", groups.length.toLocaleString(), "event groups"],
    ["Volume", totalVolume.toLocaleString(), "visible contracts"],
    ["Ready", readyCount.toLocaleString(), `${liveCount} live · ${tightCount} tight`],
    ["K+Poly Arb", bothVenueCount.toLocaleString(), `${consensusGapCount} consensus gaps`],
  ]
    .map(([label, value, sub]) => `<div class="mini-stat"><span>${label}</span><strong>${value}</strong><em>${escapeHtml(sub)}</em></div>`)
    .join("");
  el.terminalGameCount.textContent = groups.length.toLocaleString();
  el.terminalGameList.innerHTML =
    groups
      .map((group) => {
        const activeClass = group.key === selectedGroup?.key ? "active" : "";
        const topMarket = group.topMarket || {};
        const venues = [...group.venues];
        const leagues = [...group.leagues];
        const statusClass = [...group.statuses].includes("LIVE") ? "live" : "neutral";
        return `
          <button type="button" class="terminal-game-card ${activeClass}" data-terminal-game="${escapeHtml(group.key)}">
            <span class="terminal-game-top">
              <strong>${escapeHtml(compactText(group.label, 68))}</strong>
              <span class="chip ${statusClass}">${escapeHtml([...group.statuses][0] || "open")}</span>
            </span>
            <span class="terminal-venue-row">${venues.map((venue) => venueBadge(venue)).join("")}</span>
            <span class="terminal-game-meta">${escapeHtml([topMarket.sport, leagues.join("/"), formatHoursToClose(group.minHours)].filter(Boolean).join(" · "))}</span>
            <span class="terminal-game-stats">
              <span><em>Markets</em><strong>${group.markets.length}</strong></span>
              <span><em>Volume</em><strong>${group.volume.toLocaleString()}</strong></span>
              <span><em>Edge</em><strong>${group.bestEdge.toFixed(1)}c</strong></span>
              <span><em>Ready</em><strong>${group.readyCount}</strong></span>
            </span>
          </button>
        `;
      })
      .join("") || `<div class="list-item"><div class="list-sub">No games match the current filters.</div></div>`;

  if (!selectedGroup) {
    el.terminalSelectedTitle.textContent = "No game selected";
    el.terminalMarketCount.textContent = "0 markets";
    el.terminalMarketList.innerHTML = `<div class="list-item"><div class="list-sub">Loosen the filters to see market offerings.</div></div>`;
    return;
  }

  const selectedVenues = [...selectedGroup.venues].map(venueLabel);
  el.terminalSelectedTitle.textContent = `${selectedGroup.label} · ${selectedVenues.join(" + ")}`;
  el.terminalMarketCount.textContent = `${selectedGroup.markets.length} market${selectedGroup.markets.length === 1 ? "" : "s"}`;
  el.terminalMarketList.innerHTML = selectedGroup.markets
    .map((market) => {
      const activeClass = market.ticker === state.selectedTicker ? "active" : "";
      const edgeClass = Number(market.edgeYesCents || 0) >= 0 ? "positive" : "negative";
      const captureClass = Number(market.captureCents || 0) >= 0 ? "positive" : "negative";
      const signalLabel = market.scalpSignal?.tone === "ready" ? "Scalp" : market.scalpSignal?.hasLiveGame ? "Live model" : market.fillRisk?.label || "Watch";
      const mapLabel = market.hasCrossVenue || market.consensus?.hasCrossVenue ? "K + Poly" : market.venueKey === "kalshi" ? "Kalshi" : market.venueKey === "polymarket" ? "Polymarket" : market.exchange;
      return `
        <article class="terminal-market-card ${activeClass} ${venueClass(market.venueKey)}">
          <button type="button" class="terminal-market-main" data-terminal-ticker="${escapeHtml(market.ticker)}">
            <span class="terminal-market-head">
              <span>
                ${venueBadge(market.venueKey, "large")}
                <strong>${escapeHtml(marketDisplayTitle(market))}</strong>
                <em>${escapeHtml([marketOutcome(market), market.ticker].filter(Boolean).join(" · "))}</em>
              </span>
              <span class="terminal-market-chips">
                <span class="chip ${market.status === "LIVE" ? "live" : "neutral"}">${escapeHtml(market.status)}</span>
                <span class="chip ${market.hasCrossVenue || market.consensus?.hasCrossVenue ? "positive" : "neutral"}">${escapeHtml(mapLabel)}</span>
                <span class="chip ${market.scalpSignal?.tone === "ready" ? "positive" : "neutral"}">${escapeHtml(signalLabel)}</span>
              </span>
            </span>
            <span class="terminal-market-grid">
              <span><em>YES</em><strong>${formatPercentFromUnit(market.bidYes)} / ${formatPercentFromUnit(market.askYes)}</strong></span>
              <span><em>NO</em><strong>${formatPercentFromUnit(market.bidNo)} / ${formatPercentFromUnit(market.askNo)}</strong></span>
              <span><em>Model</em><strong>${formatPercentFromUnit(market.modelYes)}</strong></span>
              <span><em>Consensus</em><strong>${formatPercentFromUnit(market.consensusYes || market.consensus?.fairProbability || market.midYes)}</strong></span>
              <span><em>Edge</em><strong class="${edgeClass}">${formatSigned(market.edgeYesCents)}c</strong></span>
              <span><em>Depth</em><strong>${escapeHtml(market.orderbookDepth?.quality || market.fillRisk?.label || "est")}</strong></span>
              <span><em>Capture</em><strong class="${captureClass}">${formatSigned(market.captureCents || 0)}c</strong></span>
              <span><em>Spread</em><strong>${Number(market.spreadCents || 0).toFixed(1)}c</strong></span>
              <span><em>Volume</em><strong>${Number(market.volume || 0).toLocaleString()}</strong></span>
              <span><em>Resolve</em><strong>${escapeHtml(formatHoursToClose(market.hoursToClose))}</strong></span>
            </span>
          </button>
          <div class="terminal-market-actions">
            <button type="button" data-terminal-open="${escapeHtml(market.ticker)}">Open</button>
            <button type="button" data-terminal-ticket data-ticker="${escapeHtml(market.ticker)}" data-side="yes" data-action="buy">Buy YES</button>
            <button type="button" data-terminal-ticket data-ticker="${escapeHtml(market.ticker)}" data-side="no" data-action="buy">Buy NO</button>
          </div>
        </article>
      `;
    })
    .join("");
}

function renderActionSummary(snapshot) {
  const activeBetCount = (snapshot.activeBets || []).length;
  const readyCount = (snapshot.scalpingSuggestions || []).filter((item) => item.tone === "ready").length;
  const orderCount = (snapshot.openOrders || []).length;
  el.actionBoardSummary.textContent = `${activeBetCount} active bets · ${readyCount} ready setups · ${orderCount} working orders`;
}

function renderUiMode() {
  document.body.dataset.uiMode = state.uiMode;
  el.uiModeToggle.querySelectorAll("[data-ui-mode]").forEach((button) => {
    button.classList.toggle("active", button.dataset.uiMode === state.uiMode);
  });
  if (state.uiMode === "beginner" && ["markets", "controls", "activity"].includes(state.activeDeskView)) {
    state.activeDeskView = "window";
  }
}

function renderDeskTabs() {
  renderUiMode();
  document.body.dataset.deskView = state.activeDeskView;
  el.deskTabs.querySelectorAll("[data-desk-view]").forEach((button) => {
    button.classList.toggle("active", button.dataset.deskView === state.activeDeskView);
  });
  el.viewPanels.forEach((panel) => {
    panel.hidden = panel.dataset.viewPanel !== state.activeDeskView;
  });
}

function renderMarketMenu(snapshot) {
  const markets = sortedMarkets(filteredMarkets(snapshot));
  el.marketMenu.hidden = !state.marketMenuOpen;
  if (!state.marketMenuOpen) {
    return;
  }
  const groups = groupMarkets(markets);
  el.marketMenuList.innerHTML =
    groups
      .map((group) => {
        const marketButtons = group.markets
          .map((market) => {
            const activeClass = market.ticker === state.selectedTicker ? "active" : "";
            const edgeClass = market.edgeYesCents >= 0 ? "positive" : "negative";
            return `
              <article class="market-option ${activeClass}">
                <button type="button" class="market-option-select" data-menu-ticker="${escapeHtml(market.ticker)}">
                  <span class="market-option-top">
                    <strong>${escapeHtml(marketOptionLabel(market, group.markets.length))}</strong>
                    <span class="chip ${market.status === "LIVE" ? "live" : "neutral"}">${escapeHtml(market.status)}</span>
                  </span>
                  <span class="market-option-meta">${escapeHtml(market.ticker)}</span>
                  <span class="market-option-stats">
                    <span><em>Bid/Ask</em><strong>${formatPercentFromUnit(market.bidYes)} / ${formatPercentFromUnit(market.askYes)}</strong></span>
                    <span><em>Edge</em><strong class="${edgeClass}">${formatSigned(market.edgeYesCents)}c</strong></span>
                    <span><em>Resolve</em><strong>${escapeHtml(formatHoursToClose(market.hoursToClose))}</strong></span>
                  </span>
                </button>
                <div class="quick-order-grid" aria-label="Quick ticket buttons">
                  <button type="button" class="quick-order-btn buy" data-quick-order data-ticker="${escapeHtml(market.ticker)}" data-side="yes" data-action="buy">
                    <span>Buy YES</span><strong>${formatPercentFromUnit(market.bidYes)}</strong>
                  </button>
                  <button type="button" class="quick-order-btn sell" data-quick-order data-ticker="${escapeHtml(market.ticker)}" data-side="yes" data-action="sell">
                    <span>Sell YES</span><strong>${formatPercentFromUnit(market.askYes)}</strong>
                  </button>
                  <button type="button" class="quick-order-btn buy" data-quick-order data-ticker="${escapeHtml(market.ticker)}" data-side="no" data-action="buy">
                    <span>Buy NO</span><strong>${formatPercentFromUnit(market.askNo)}</strong>
                  </button>
                  <button type="button" class="quick-order-btn sell" data-quick-order data-ticker="${escapeHtml(market.ticker)}" data-side="no" data-action="sell">
                    <span>Sell NO</span><strong>${formatPercentFromUnit(market.bidNo)}</strong>
                  </button>
                </div>
              </article>
            `;
          })
          .join("");
        return `
          <section class="market-menu-group ${group.markets.length === 1 ? "single" : ""}">
            ${
              group.markets.length === 1
                ? ""
                : `<div class="market-menu-group-head">
                    <strong>${escapeHtml(group.label)}</strong>
                    <span>${group.markets.length} options</span>
                  </div>`
            }
            <div class="market-option-grid">${marketButtons}</div>
          </section>
        `;
      })
      .join("") || `<div class="list-item"><div class="list-sub">No markets match the current view.</div></div>`;
}

function renderVolumeLeaders(snapshot) {
  const leaders = sortedMarkets(snapshot.markets || [])
    .sort((a, b) => Number(b.volume || 0) - Number(a.volume || 0))
    .slice(0, 8);
  renderList(
    el.volumeLeadersList,
    leaders,
    (market) => `
      <button type="button" class="volume-leader-card" data-volume-ticker="${escapeHtml(market.ticker)}">
        <span>
          <strong>${escapeHtml(marketDisplayTitle(market))}</strong>
          <em>${escapeHtml([market.sport, market.league, marketOutcome(market)].filter(Boolean).join(" · "))}</em>
        </span>
        <span>
          <strong>${Number(market.volume || 0).toLocaleString()}</strong>
          <em>${Number(market.volume24h || 0).toLocaleString()} 24h · ${formatPercentFromUnit(market.bidYes)} / ${formatPercentFromUnit(market.askYes)}</em>
        </span>
      </button>
    `,
    "No volume leaders loaded."
  );
}

function renderArbMap(snapshot) {
  const arb = snapshot.arb || {};
  const rows = (arb.watchlist || []).slice(0, 8);
  const opportunityCount = (arb.opportunities || []).length;
  el.arbMapSummary.textContent = `${arb.trackedPairs || 0} canonical markets · ${arb.readyPairs || 0} mapped pairs · ${opportunityCount} live cross-venue edges`;
  renderList(
    el.arbMapList,
    rows,
    (item) => `
      <button type="button" class="arb-card" data-arb-ticker="${escapeHtml(item.primaryTicker)}">
        <span class="arb-card-head">
          <strong>${escapeHtml(compactText(item.canonicalMarket || item.primaryTicker, 88))}</strong>
          <em>${escapeHtml(String(item.status || "").includes("awaiting") ? "Awaiting map" : "Mapped")}</em>
        </span>
        <span class="arb-card-meta">${escapeHtml([item.outcome, (item.venueLabels || item.venues || []).join(" / "), item.primaryTicker].filter(Boolean).join(" · "))}</span>
        <span class="arb-card-grid">
          <span><em>Volume</em><strong>${Number(item.volume || 0).toLocaleString()}</strong></span>
          <span><em>Venues</em><strong>${(item.venues || []).length}</strong></span>
          <span><em>Ready</em><strong>${Number(item.readinessScore || 0).toFixed(0)}</strong></span>
          <span><em>Net Edge</em><strong class="${Number(item.netEdgeCents || 0) >= 0 ? "positive" : "negative"}">${formatSigned(item.netEdgeCents || 0)}c</strong></span>
        </span>
        <span class="arb-card-note">${escapeHtml(item.nextStep || "Waiting for a second venue adapter to publish comparable contracts.")}</span>
      </button>
    `,
    "No canonical venue map loaded."
  );
}

function selectedMarket(snapshot) {
  return (snapshot.markets || []).find((item) => item.ticker === state.selectedTicker) || snapshot.focusMarket;
}

function beginnerMarkets(snapshot) {
  const byVolume = [...filteredMarkets(snapshot)]
    .sort(
      (a, b) =>
        Number(b.volume || 0) - Number(a.volume || 0) ||
        Number(b.volume24h || 0) - Number(a.volume24h || 0) ||
        Number(b.priorityScore || 0) - Number(a.priorityScore || 0)
    );
  return uniqueByMarketFamily(byVolume, 10);
}

function payoffCopy(price, quantity, action, side) {
  const contracts = Math.max(1, Number(quantity || 1));
  const stake = price * contracts;
  const remaining = (1 - price) * contracts;
  const outcome = side.toUpperCase();
  if (action === "buy") {
    return `Pay ${formatMoney(stake)} now. If ${outcome} wins, max profit is ${formatMoney(remaining)}; max loss is ${formatMoney(stake)}.`;
  }
  return `Receive ${formatMoney(stake)} now. If ${outcome} wins, max loss is ${formatMoney(remaining)}; max profit is ${formatMoney(stake)}.`;
}

function immediatePriceForOrder(market, side, action) {
  if (side === "yes") {
    return action === "buy" ? market.askYes : market.bidYes;
  }
  return action === "buy" ? market.askNo : market.bidNo;
}

function saveFavorites() {
  window.localStorage.setItem("kalshiScalpxrFavorites", JSON.stringify([...state.favorites]));
}

function toggleFavorite(ticker) {
  if (state.favorites.has(ticker)) {
    state.favorites.delete(ticker);
  } else {
    state.favorites.add(ticker);
  }
  saveFavorites();
}

function renderVenueComparisonStrip(market) {
  const comparison = market.venueComparison;
  const rows = comparison?.rows || [];
  if (!rows.length) {
    return "";
  }
  const sourceLabel = comparison.mappingSource === "fuzzy_event_match" ? "event match" : comparison.mappingSource === "canonical_or_event_key" ? "same event" : "single venue";
  const edge = Number(comparison.crossVenueEdgeCents || 0);
  return `
    <div class="venue-compare-strip">
      <div class="venue-compare-head">
        <span>
          <strong>Venue View</strong>
          <em>${escapeHtml(sourceLabel)} · ${rows.length} quote${rows.length === 1 ? "" : "s"} · cross edge ${formatSigned(edge)}c</em>
        </span>
        <span class="venue-compare-badges">${rows.map((row) => venueBadge(row.venueKey, row.isCurrent ? "active" : "")).join("")}</span>
      </div>
      <div class="venue-switch-grid">
        ${rows
          .map(
            (row) => `
              <button type="button" class="venue-switch-card ${row.isCurrent ? "active" : ""} ${venueClass(row.venueKey)}" data-venue-switch-ticker="${escapeHtml(row.ticker)}">
                <span class="venue-switch-top">
                  ${venueBadge(row.venueKey)}
                  <em>${escapeHtml(row.isCurrent ? "Current" : "Switch")}</em>
                </span>
                <strong>${formatPercentFromUnit(row.midYes)}</strong>
                <span class="venue-switch-gridlet">
                  <span><em>YES</em><b>${formatPercentFromUnit(row.bidYes)} / ${formatPercentFromUnit(row.askYes)}</b></span>
                  <span><em>NO</em><b>${formatPercentFromUnit(row.bidNo)} / ${formatPercentFromUnit(row.askNo)}</b></span>
                  <span><em>Vol</em><b>${Number(row.volume || 0).toLocaleString()}</b></span>
                  <span><em>Resolve</em><b>${escapeHtml(formatHoursToClose(row.hoursToClose))}</b></span>
                </span>
              </button>
            `
          )
          .join("")}
      </div>
    </div>
  `;
}

function renderSimpleMarketWindow(snapshot) {
  const market = selectedMarket(snapshot);
  if (!market) {
    el.simpleMarketWindow.innerHTML = `<div class="list-item"><div class="list-sub">No market selected.</div></div>`;
    return;
  }
  const price = immediatePriceForOrder(market, state.simpleSide, state.simpleAction);
  const quantity = Math.max(1, Number(state.simpleQuantity || 1));
  const bidLeft = Math.max(1, Math.min(99, market.bidYes * 100));
  const askLeft = Math.max(1, Math.min(99, market.askYes * 100));
  const modelLeft = Math.max(1, Math.min(99, market.modelYes * 100));
  const edgeClass = market.edgeYesCents >= 0 ? "positive" : "negative";
  const isFavorite = state.favorites.has(market.ticker);
  el.simpleMarketWindow.innerHTML = `
    ${renderVenueComparisonStrip(market)}
    <div class="market-window-main ${venueClass(market.venueKey)}">
      <div>
        <div class="window-kicker">${venueBadge(market.venueKey, "large")} ${escapeHtml([market.sport, market.league, formatHoursToClose(market.hoursToClose)].filter(Boolean).join(" · "))}</div>
        <div class="window-title">${escapeHtml(marketDisplayTitle(market))}</div>
        <div class="window-meta">${escapeHtml([marketOutcome(market), market.ticker].filter(Boolean).join(" · "))}</div>
      </div>
      <div class="window-actions">
        <button type="button" class="favorite-btn ${isFavorite ? "active" : ""}" data-favorite-toggle="${escapeHtml(market.ticker)}">${isFavorite ? "Saved" : "Save"}</button>
        <span class="chip ${market.status === "LIVE" ? "live" : "neutral"}">${escapeHtml(market.status)}</span>
      </div>
    </div>
    <div class="price-ladder">
      <div class="price-ladder-head">
        <span>Market Probability</span>
        <strong>${formatPercentFromUnit(market.midYes)}</strong>
      </div>
      <div class="price-track">
        <span class="price-range"></span>
        <span class="price-marker bid" style="left:${bidLeft}%"></span>
        <span class="price-marker ask" style="left:${askLeft}%"></span>
        <span class="price-marker model" style="left:${modelLeft}%"></span>
      </div>
      <div class="price-track-labels">
        <span>Bid ${formatPercentFromUnit(market.bidYes)}</span>
        <span>Model ${formatPercentFromUnit(market.modelYes)}</span>
        <span>Ask ${formatPercentFromUnit(market.askYes)}</span>
      </div>
    </div>
    <div class="outcome-grid">
      <button type="button" class="outcome-card ${state.simpleSide === "yes" ? "active" : ""}" data-simple-side="yes">
        <span>YES</span>
        <strong>${formatPercentFromUnit(immediatePriceForOrder(market, "yes", state.simpleAction))}</strong>
        <em>Outcome happens</em>
      </button>
      <button type="button" class="outcome-card ${state.simpleSide === "no" ? "active" : ""}" data-simple-side="no">
        <span>NO</span>
        <strong>${formatPercentFromUnit(immediatePriceForOrder(market, "no", state.simpleAction))}</strong>
        <em>Outcome does not happen</em>
      </button>
    </div>
    <div class="simple-ticket">
      <div class="simple-action-row" aria-label="Buy or sell">
        <button type="button" class="${state.simpleAction === "buy" ? "active" : ""}" data-simple-action="buy">Buy</button>
        <button type="button" class="${state.simpleAction === "sell" ? "active" : ""}" data-simple-action="sell">Sell</button>
      </div>
      <label>
        Contracts
        <input id="simple-order-quantity" type="number" min="1" max="50" step="1" value="${quantity}">
      </label>
      <div class="simple-ticket-price">
        <span>${escapeHtml(state.simpleAction.toUpperCase())} ${escapeHtml(state.simpleSide.toUpperCase())}</span>
        <strong>${formatPercentFromUnit(price)}</strong>
      </div>
      <div class="simple-payoff">${escapeHtml(payoffCopy(price, quantity, state.simpleAction, state.simpleSide))}</div>
      <button type="button" class="primary-btn simple-submit-btn" data-simple-submit>Place Paper Trade</button>
    </div>
    <div class="window-stat-grid">
      <div class="mini-stat"><span>Volume</span><strong>${Number(market.volume || 0).toLocaleString()}</strong></div>
      <div class="mini-stat"><span>Spread</span><strong>${Number(market.spreadCents || 0).toFixed(1)}c</strong></div>
      <div class="mini-stat"><span>Model Edge</span><strong class="${edgeClass}">${formatSigned(market.edgeYesCents)}c</strong></div>
      <div class="mini-stat"><span>Consensus</span><strong>${formatPercentFromUnit(market.consensusYes || market.consensus?.fairProbability || market.midYes)}</strong></div>
      <div class="mini-stat"><span>Venue Map</span><strong>${market.venueComparison?.hasCrossVenue ? "Kalshi + Polymarket" : venueLabel(market.venueKey)}</strong></div>
      <div class="mini-stat"><span>Capture</span><strong class="${Number(market.captureCents || 0) >= 0 ? "positive" : "negative"}">${formatSigned(market.captureCents || 0)}c</strong></div>
      <div class="mini-stat"><span>Raw Scalp Edge</span><strong class="${Number(market.rawScalpEdgeCents || 0) >= 0 ? "positive" : "negative"}">${formatSigned(market.rawScalpEdgeCents || 0)}c</strong></div>
      <div class="mini-stat"><span>Required Edge</span><strong>${Number(market.requiredScalpEdgeCents || 0).toFixed(1)}c</strong></div>
      <div class="mini-stat"><span>Fill Risk</span><strong>${escapeHtml(market.fillRisk?.label || "unknown")}</strong></div>
      <div class="mini-stat"><span>Data Quality</span><strong>${escapeHtml(market.dataQuality || "unknown")}</strong></div>
    </div>
  `;
}

function renderSimpleMarketList(snapshot) {
  const markets = beginnerMarkets(snapshot);
  renderList(
    el.simpleMarketList,
    markets,
    (market) => `
      <button type="button" class="simple-market-row ${market.ticker === state.selectedTicker ? "active" : ""}" data-simple-ticker="${escapeHtml(market.ticker)}">
        <span>
          ${venueBadge(market.venueKey)}
          <strong>${escapeHtml(marketDisplayTitle(market))}</strong>
          <em>${escapeHtml([market.sport, market.league, formatHoursToClose(market.hoursToClose)].filter(Boolean).join(" · "))}</em>
        </span>
        <span>
          <strong>${formatPercentFromUnit(market.midYes)}</strong>
          <em>${Number(market.volume || 0).toLocaleString()} vol</em>
        </span>
      </button>
    `,
    "No beginner markets match the current filter."
  );
}

function renderMarketExplainer(snapshot) {
  const market = selectedMarket(snapshot);
  if (!market) {
    el.marketExplainer.innerHTML = "";
    return;
  }
  const yesPrice = immediatePriceForOrder(market, "yes", "buy");
  const noPrice = immediatePriceForOrder(market, "no", "buy");
  const edgeClass = market.edgeYesCents >= 0 ? "positive" : "negative";
  el.marketExplainer.innerHTML = `
    <div class="explainer-grid">
      <div>
        <h3>Explain This Market</h3>
        <p>YES pays out if ${escapeHtml(marketOutcome(market) || "the stated outcome")} happens. NO pays out if it does not happen.</p>
        <p>Buying YES at ${formatPercentFromUnit(yesPrice)} risks ${formatMoney(yesPrice)} to win ${formatMoney(1 - yesPrice)} per contract. Buying NO at ${formatPercentFromUnit(noPrice)} risks ${formatMoney(noPrice)} to win ${formatMoney(1 - noPrice)} per contract.</p>
      </div>
      <div>
        <h3>Model Read</h3>
        <p>The model estimates ${formatPercentFromUnit(market.modelYes)} versus a market midpoint of ${formatPercentFromUnit(market.midYes)}.</p>
        <p class="${edgeClass}">Current model edge: ${formatSigned(market.edgeYesCents)}c. Consensus fair is ${formatPercentFromUnit(market.consensusYes || market.consensus?.fairProbability || market.midYes)}.</p>
      </div>
      <div>
        <h3>Tradeability</h3>
        <p>${escapeHtml(market.fillRisk?.note || "Fill-risk scoring is warming up.")}</p>
        <p>Need ${Number(market.requiredScalpEdgeCents || 0).toFixed(1)}c raw edge for a scalp; current capture is ${formatSigned(market.captureCents || 0)}c.</p>
      </div>
    </div>
  `;
}

function renderLiveScalp(snapshot) {
  const market = selectedMarket(snapshot);
  if (!market?.scalpSignal) {
    el.liveScalpCard.innerHTML = `<div class="list-sub">No scalp signal loaded.</div>`;
    return;
  }
  const signal = market.scalpSignal;
  const game = signal.game || {};
  const toneClass = signal.tone === "ready" ? "positive" : signal.tone === "caution" ? "negative" : "";
  el.liveScalpCard.innerHTML = `
    <div class="lab-grid">
      <div><span>Status</span><strong class="${toneClass}">${escapeHtml(signal.label)}</strong></div>
      <div><span>Side</span><strong>${escapeHtml(signal.action.toUpperCase())} ${escapeHtml(signal.side.toUpperCase())}</strong></div>
      <div><span>Raw Edge</span><strong class="${Number(signal.rawEdgeCents || 0) >= 0 ? "positive" : "negative"}">${formatSigned(signal.rawEdgeCents || 0)}c</strong></div>
      <div><span>Capture</span><strong class="${Number(signal.captureCents || 0) >= 0 ? "positive" : "negative"}">${formatSigned(signal.captureCents || 0)}c</strong></div>
    </div>
    <div class="list-sub">${escapeHtml(signal.reason)}</div>
    <div class="list-sub">${
      signal.hasLiveGame
        ? `${escapeHtml(game.awayTeam || "")} ${game.awayScore ?? ""} · ${escapeHtml(game.homeTeam || "")} ${game.homeScore ?? ""} · ${escapeHtml(formatLiveGameClock(game))}`
        : "Waiting for a live game-state match."
    }</div>
  `;
}

function renderWhySignal(snapshot) {
  const market = selectedMarket(snapshot);
  const signal = market?.whySignal;
  if (!signal) {
    el.whySignalCard.innerHTML = `<div class="list-sub">Signal explanation unavailable.</div>`;
    return;
  }
  const tone = signal.tone === "ready" ? "positive" : signal.tone === "watch" ? "priority" : "neutral";
  el.whySignalCard.innerHTML = `
    <div class="signal-top compact">
      <div>
        <div class="summary-label">Decision</div>
        <div class="signal-title">${escapeHtml(signal.headline || "No read")}</div>
      </div>
      <span class="chip ${tone}">${escapeHtml(signal.action || "Wait")}</span>
    </div>
    <div class="lab-grid">
      ${(signal.modelBreakdown || [])
        .map((item) => `<div><span>${escapeHtml(item.label)}</span><strong>${escapeHtml(item.value)}</strong></div>`)
        .join("")}
    </div>
    <div class="reason-list">
      ${(signal.bullets || []).map((item) => `<p>${escapeHtml(item)}</p>`).join("")}
      ${(signal.blockers || []).map((item) => `<p class="negative">${escapeHtml(item)}</p>`).join("")}
    </div>
  `;
}

function renderSourceStack(snapshot) {
  const market = selectedMarket(snapshot);
  const stack = market?.sourceStack;
  if (!stack) {
    el.sourceStackCard.innerHTML = `<div class="list-sub">Source stack unavailable.</div>`;
    return;
  }
  el.sourceStackCard.innerHTML = `
    <div class="source-quality">
      <span>Quality</span>
      <strong>${escapeHtml(stack.qualityLabel || "unknown")} · ${Math.round(Number(stack.qualityScore || 0) * 100)}%</strong>
    </div>
    <div class="source-stack-list">
      ${(stack.sources || [])
        .map(
          (source) => `
            <div class="source-row">
              <span>
                <strong>${escapeHtml(source.label)}</strong>
                <em>${escapeHtml(source.detail || source.state || "")}</em>
              </span>
              <span class="chip ${Number(source.confidence || 0) >= 0.65 ? "positive" : Number(source.confidence || 0) >= 0.42 ? "priority" : "neutral"}">${escapeHtml(source.state || "n/a")}</span>
            </div>
          `
        )
        .join("")}
    </div>
  `;
}

function renderFavorites(snapshot) {
  const favorites = (snapshot.markets || []).filter((market) => state.favorites.has(market.ticker));
  renderList(
    el.favoritesList,
    favorites.slice(0, 8),
    (market) => `
      <button type="button" class="simple-market-row" data-simple-ticker="${escapeHtml(market.ticker)}">
        <span><strong>${escapeHtml(marketDisplayTitle(market))}</strong><em>${escapeHtml([market.sport, market.league].filter(Boolean).join(" · "))}</em></span>
        <span><strong>${formatPercentFromUnit(market.midYes)}</strong><em>${formatSigned(market.edgeYesCents)}c</em></span>
      </button>
    `,
    "No favorites yet."
  );
}

function modelAlerts(snapshot) {
  const alertsByFamily = new Map();
  const markets = snapshot.markets || [];
  const priority = { scalp: 4, edge: 3, time: 2, liquidity: 1 };
  const ensureAlert = (market) => {
    const key = normalizeKey(market.matchup || market.title || marketDisplayTitle(market)) || market.ticker;
    if (!alertsByFamily.has(key)) {
      alertsByFamily.set(key, {
        ticker: market.ticker,
        title: marketFamilyLabel(market),
        tags: [],
        details: [],
        priority: 0,
      });
    }
    return alertsByFamily.get(key);
  };
  const addAlert = (market, tone, detail) => {
    const alert = ensureAlert(market);
    if (!alert.tags.includes(tone)) alert.tags.push(tone);
    if (!alert.details.includes(detail)) alert.details.push(detail);
    alert.priority = Math.max(alert.priority, priority[tone] || 0);
  };
  markets.forEach((market) => {
    if (Math.abs(Number(market.edgeYesCents || 0)) >= 3) {
      addAlert(market, "edge", `Model edge ${formatSigned(market.edgeYesCents)}c`);
    }
    if (market.scalpSignal?.tone === "ready") {
      addAlert(market, "scalp", `Capture ${formatSigned(market.scalpSignal.captureCents || 0)}c`);
    }
    if (Number(market.spreadCents || 99) <= 1.5 && Number(market.volume || 0) > 10000) {
      addAlert(market, "liquidity", `Tight ${Number(market.spreadCents).toFixed(1)}c spread`);
    }
    if (Number(market.hoursToClose) <= 2) {
      addAlert(market, "time", `Closes in ${formatHoursToClose(market.hoursToClose)}`);
    }
    if (Math.abs(Number(market.consensusEdgeCents || market.consensus?.edgeToConsensusCents || 0)) >= 2) {
      addAlert(market, "edge", `Consensus gap ${formatSigned(market.consensusEdgeCents || market.consensus?.edgeToConsensusCents || 0)}c`);
    }
    if (market.sourceStack?.stale) {
      addAlert(market, "liquidity", "Check stale source before trading");
    }
  });
  return [...alertsByFamily.values()]
    .sort((a, b) => b.priority - a.priority || b.tags.length - a.tags.length)
    .slice(0, 8);
}

function renderAlerts(snapshot) {
  renderList(
    el.alertList,
    modelAlerts(snapshot),
    (alert) => `
      <button type="button" class="alert-row" data-simple-ticker="${escapeHtml(alert.ticker)}">
        <span class="alert-tags">${alert.tags.map((tag) => `<span class="chip priority">${escapeHtml(tag)}</span>`).join("")}</span>
        <strong>${escapeHtml(compactText(alert.title, 58))}</strong>
        <em>${escapeHtml(alert.details.join(" · "))}</em>
      </button>
    `,
    "No alerts from the current feed."
  );
}

function renderModelLab(snapshot) {
  const lab = snapshot.diagnostics?.modelLab;
  if (!lab) {
    el.modelLabCard.innerHTML = `<div class="list-sub">Model diagnostics unavailable.</div>`;
    return;
  }
  const backtest = lab.backtest || {};
  const sourceQuality = lab.sourceQuality || {};
  const bucket = (lab.buckets || []).find((item) => item.count >= 3) || (lab.buckets || [])[0];
  el.modelLabCard.innerHTML = `
    <div class="lab-grid">
      <div><span>Proxy Brier</span><strong>${lab.proxyBrier === null ? "--" : Number(lab.proxyBrier).toFixed(4)}</strong></div>
      <div><span>Signals</span><strong>${backtest.trades || 0}</strong></div>
      <div><span>Proxy P/L</span><strong class="${Number(backtest.proxyPnlCents || 0) >= 0 ? "positive" : "negative"}">${formatSigned(backtest.proxyPnlCents || 0)}c</strong></div>
      <div><span>Win Rate</span><strong>${backtest.winRatePct === null || backtest.winRatePct === undefined ? "--" : `${Number(backtest.winRatePct).toFixed(1)}%`}</strong></div>
      <div><span>Data Quality</span><strong>${Math.round(Number(sourceQuality.avgDataQualityScore || 0) * 100)}%</strong></div>
      <div><span>Cross Venue</span><strong>${Number(sourceQuality.crossVenueCoveragePct || 0).toFixed(1)}%</strong></div>
    </div>
    <div class="list-sub">${bucket ? `${bucket.label}: model ${bucket.avgModelPct}% vs market ${bucket.avgMarketPct}% across ${bucket.count} markets.` : "Bucket data will appear after markets load."}</div>
    <div class="list-sub">Consensus coverage ${Number(sourceQuality.consensusCoveragePct || 0).toFixed(1)}% · depth score ${Number(sourceQuality.avgDepthScore || 0).toFixed(1)}.</div>
  `;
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

function hydrateSelectOptions(markets, pickerMarkets = markets) {
  const signature = [
    markets.map((market) => market.ticker).join("|"),
    pickerMarkets.map((market) => market.ticker).join("|"),
  ].join("::");
  if (signature === state.optionSignature) {
    return;
  }
  state.optionSignature = signature;
  const previousStrategy = el.strategyFocus.value;
  const previousOrder = el.orderTicker.value;
  const previousMarket = el.marketPicker.value;
  const options = buildGroupedOptions(markets);
  const pickerOptions = buildGroupedOptions(pickerMarkets);
  el.marketPicker.innerHTML = pickerOptions;
  el.strategyFocus.innerHTML = options;
  el.orderTicker.innerHTML = options;
  el.marketPicker.value = pickerMarkets.some((market) => market.ticker === previousMarket)
    ? previousMarket
    : pickerMarkets.some((market) => market.ticker === state.selectedTicker)
    ? state.selectedTicker
    : pickerMarkets[0]?.ticker || "";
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
  hydrateSelectOptions(snapshot.markets, marketPickerMarkets(snapshot));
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
  el.marketPicker.value = state.selectedTicker;
  el.orderTicker.value = state.selectedTicker;
  updateTicketPriceHint();
  state.controlsHydrated = true;
}

function renderSummary(snapshot) {
  const summary = snapshot.summary;
  const cards = [
    ["Paper Account", formatMoney(summary.paperBalance), "balance plus open P/L"],
    ["Locked In", formatMoney(summary.realizedPnl), "closed paper P/L"],
    ["Open P/L", formatMoney(summary.unrealizedPnl), "live position mark"],
    ["At Risk", formatMoney(summary.grossExposure), "current exposure"],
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
  const markets = sortedMarkets(filteredMarkets(snapshot));
  const visibleMarkets = markets.slice(0, 80);
  const countText =
    visibleMarkets.length === markets.length ? `${markets.length}` : `${visibleMarkets.length}/${markets.length}`;
  const sortLabel = state.marketSort === "volume" ? "volume" : state.marketSort === "edge" ? "edge" : state.marketSort === "soon" ? "soonest" : "timing";
  el.marketTimestamp.textContent = `${countText} shown · ${sortLabel} · Feed ${latestTimestamp.toLocaleTimeString()}`;
  const rows = visibleMarkets
    .map((market) => {
      const activeClass = market.ticker === state.selectedTicker ? "active" : "";
      const edgeClass = market.edgeYesCents >= 0 ? "edge-up" : "edge-down";
      return `
        <tr class="${activeClass}" data-ticker="${escapeHtml(market.ticker)}">
          <td>
            <div class="market-title">${escapeHtml(marketDisplayTitle(market))}</div>
            <div class="market-meta">${escapeHtml([market.sport, market.league, marketMetaLine(market)].filter(Boolean).join(" · "))}</div>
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
  el.watchlistBody.innerHTML = rows || `<tr><td colspan="8">No markets match the current view.</td></tr>`;
}

function renderFocusMarket(snapshot) {
  const market =
    snapshot.markets.find((item) => item.ticker === state.selectedTicker) || snapshot.focusMarket;
  if (!market) {
    el.focusMarketCard.innerHTML = `<div class="list-sub">No focus market loaded.</div>`;
    return;
  }
  state.selectedTicker = market.ticker;
  el.marketPicker.value = market.ticker;
  const family = marketFamilyLabel(market);
  const titleKey = normalizeKey(market.title);
  const familyKey = normalizeKey(family);
  const outcome = marketOutcome(market);
  const kickerParts = [
    familyKey && familyKey !== titleKey ? family : "",
    outcome && !normalizeKey(market.title).includes(normalizeKey(outcome)) ? outcome : "",
    market.ticker,
  ].filter(Boolean);
  el.focusMarketCard.innerHTML = `
    <div class="focus-header">
      <div>
        <div class="focus-title">${escapeHtml(marketDisplayTitle(market))}</div>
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
      <div class="mini-stat"><span>Model</span><strong>${formatPercentFromUnit(market.modelYes)}</strong></div>
      <div class="mini-stat"><span>Edge</span><strong class="${market.edgeYesCents >= 0 ? "positive" : "negative"}">${formatSigned(market.edgeYesCents)}c</strong></div>
      <div class="mini-stat"><span>Resolve</span><strong>${escapeHtml(market.resolutionBucket || "unknown")} · ${escapeHtml(formatHoursToClose(market.hoursToClose))}</strong></div>
      <div class="mini-stat"><span>Activity</span><strong>${market.liquidity} liq · ${market.volume} vol</strong></div>
      <div class="mini-stat note-stat"><span>Feed</span><strong>${escapeHtml(compactMarketNote(market))}</strong></div>
    </div>
  `;
}

function toneClass(tone) {
  if (tone === "ready") return "positive";
  if (tone === "caution") return "danger";
  if (tone === "watch") return "priority";
  return "neutral";
}

function renderActiveBets(snapshot) {
  const bets = snapshot.activeBets || [];
  renderList(
    el.activeBetsList,
    bets,
    (bet) => {
      const exitText = bet.suggestedExitPrice
        ? `${escapeHtml(bet.nextAction)} @ ${formatPercentFromUnit(bet.suggestedExitPrice)}`
        : escapeHtml(bet.nextAction);
      const orderText = bet.openOrderCount
        ? `${bet.openOrderCount} working order${bet.openOrderCount === 1 ? "" : "s"}`
        : "No working orders";
      return `
        <div class="bet-card" data-bet-ticker="${escapeHtml(bet.ticker)}">
          <div class="bet-top">
            <div>
              <div class="market-title">${escapeHtml(marketDisplayTitle(bet))}</div>
              <div class="market-meta">${escapeHtml([bet.ticker, bet.direction, orderText].filter(Boolean).join(" · "))}</div>
            </div>
            <span class="chip ${toneClass(bet.timingTone)}">${escapeHtml(bet.timingLabel)}</span>
          </div>
          <div class="bet-metrics">
            <div><span>Event %</span><strong>${formatPercentValue(bet.eventProbabilityPct)}</strong></div>
            <div><span>Model %</span><strong>${formatPercentValue(bet.modelProbabilityPct)}</strong></div>
            <div><span>Target</span><strong>${bet.targetProbabilityPct === null ? "--" : formatPercentValue(bet.targetProbabilityPct)}</strong></div>
            <div><span>Open P/L</span><strong class="${bet.unrealizedPnl >= 0 ? "positive" : "negative"}">${formatMoney(bet.unrealizedPnl)}</strong></div>
          </div>
          <div class="bet-action">
            <span>${exitText}</span>
            <strong>${formatSigned(bet.targetProgressCents)}c / ${Number(bet.targetRemainingCents).toFixed(1)}c left</strong>
          </div>
          <div class="list-sub">${escapeHtml(bet.timingReason)} · ${escapeHtml(bet.modelSource)} ${Math.round(Number(bet.modelConfidence || 0) * 100)}%</div>
        </div>
      `;
    },
    "No active paper bets."
  );
}

function renderTimingSuggestions(snapshot) {
  const suggestions = uniqueByMarketFamily(snapshot.scalpingSuggestions || [], 4);
  renderList(
    el.timingList,
    suggestions,
    (item) => `
      <div class="suggestion-card" data-suggestion-ticker="${escapeHtml(item.ticker)}">
        <div class="suggestion-top">
          <div>
            <div class="market-title">${escapeHtml(marketDisplayTitle(item))}</div>
            <div class="market-meta">${escapeHtml(
              [item.resolutionBucket || "unknown", formatHoursToClose(item.hoursToClose)].join(" · ")
            )}</div>
          </div>
          <span class="chip ${toneClass(item.tone)}">${escapeHtml(item.timingLabel)}</span>
        </div>
        <div class="suggestion-grid">
          <div><span>Event %</span><strong>${formatPercentValue(item.eventProbabilityPct)}</strong></div>
          <div><span>Model %</span><strong>${formatPercentValue(item.modelProbabilityPct)}</strong></div>
          <div><span>EV</span><strong class="${item.passiveEvCents >= 0 ? "positive" : "negative"}">${formatSigned(item.passiveEvCents)}c</strong></div>
        </div>
        <div class="bet-action">
          <span>${escapeHtml(item.action.toUpperCase())} ${escapeHtml(item.side.toUpperCase())}</span>
          <strong>post ${formatPercentFromUnit(item.passivePrice)}</strong>
        </div>
        <div class="list-sub">${escapeHtml(item.reason)} · ${escapeHtml(item.ticker)} · ${escapeHtml(item.modelSource)} ${Math.round(Number(item.modelConfidence || 0) * 100)}%</div>
      </div>
    `,
    "No timing suggestions yet."
  );
}

function renderOrders(snapshot) {
  const orders = snapshot.openOrders || [];
  el.ordersSummary.textContent = orders.length
    ? `${orders.length} resting order${orders.length === 1 ? "" : "s"} awaiting fill or cancellation.`
    : "No resting paper orders.";
  el.ordersBody.innerHTML =
    orders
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
  if (!snapshot.markets.some((market) => market.ticker === state.selectedTicker)) {
    state.selectedTicker = snapshot.focusMarket.ticker;
  }
  hydrateSelectOptions(snapshot.markets, marketPickerMarkets(snapshot));
  renderSummary(snapshot);
  renderMarketControls(snapshot);
  renderMarketMenu(snapshot);
  renderTerminal(snapshot);
  renderActionSummary(snapshot);
  renderDeskTabs();
  renderActiveBets(snapshot);
  renderTimingSuggestions(snapshot);
  renderSimpleMarketWindow(snapshot);
  renderSimpleMarketList(snapshot);
  renderMarketExplainer(snapshot);
  renderFavorites(snapshot);
  renderAlerts(snapshot);
  renderLiveScalp(snapshot);
  renderWhySignal(snapshot);
  renderSourceStack(snapshot);
  renderModelLab(snapshot);
  renderVolumeLeaders(snapshot);
  renderArbMap(snapshot);
  renderWatchlist(snapshot);
  renderFocusMarket(snapshot);
  renderOrders(snapshot);
  renderPositions(snapshot);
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

function selectTicker(ticker, showMarkets = true) {
  const snapshot = currentSnapshot();
  if (!snapshot || !ticker) return;
  state.selectedTicker = ticker;
  if (showMarkets) {
    state.activeDeskView = "window";
  }
  renderAll(snapshot);
  el.marketPicker.value = state.selectedTicker;
  el.orderTicker.value = state.selectedTicker;
  updateTicketPriceHint();
}

function openTradeReview() {
  const snapshot = currentSnapshot();
  if (!snapshot) return;
  const market = selectedMarket(snapshot);
  if (!market) return;
  const quantityInput = document.getElementById("simple-order-quantity");
  const quantity = Math.max(1, Math.min(50, Number(quantityInput?.value || state.simpleQuantity || 1)));
  const price = immediatePriceForOrder(market, state.simpleSide, state.simpleAction);
  state.simpleQuantity = quantity;
  state.pendingSimpleOrder = {
    ticker: market.ticker,
    side: state.simpleSide,
    action: state.simpleAction,
    price,
    quantity,
  };
  el.tradeReviewBody.innerHTML = `
    <div class="review-grid">
      <div><span>Market</span><strong>${escapeHtml(marketDisplayTitle(market))}</strong></div>
      <div><span>Order</span><strong>${escapeHtml(state.simpleAction.toUpperCase())} ${escapeHtml(state.simpleSide.toUpperCase())}</strong></div>
      <div><span>Price</span><strong>${formatPercentFromUnit(price)}</strong></div>
      <div><span>Contracts</span><strong>${quantity}</strong></div>
    </div>
    <div class="simple-payoff">${escapeHtml(payoffCopy(price, quantity, state.simpleAction, state.simpleSide))}</div>
    <div class="list-sub">Model ${formatPercentFromUnit(market.modelYes)} · Edge ${formatSigned(market.edgeYesCents)}c · ${escapeHtml(market.fillRisk?.label || "unknown")} fill risk</div>
  `;
  el.tradeReviewModal.hidden = false;
}

async function submitSimpleOrder() {
  const orderPayload = state.pendingSimpleOrder;
  if (!orderPayload) return;
  try {
    const order = await fetchJson("/api/order", {
      method: "POST",
      body: JSON.stringify({
        ticker: orderPayload.ticker,
        side: orderPayload.side,
        action: orderPayload.action,
        price: orderPayload.price,
        quantity: orderPayload.quantity,
        postOnly: false,
      }),
    });
    const nextSnapshot = await fetchJson("/api/state");
    state.snapshot = nextSnapshot;
    state.pendingSimpleOrder = null;
    el.tradeReviewModal.hidden = true;
    renderAll(nextSnapshot);
    showToast(`Paper trade ${order.status}.`);
  } catch (error) {
    showToast(error.message, true);
  }
}

function priceForOrder(market, side, action) {
  if (side === "yes") {
    return action === "buy" ? market.bidYes : market.askYes;
  }
  return action === "buy" ? market.askNo : market.bidNo;
}

function stageQuickOrder(ticker, side, action) {
  const snapshot = currentSnapshot();
  if (!snapshot) return;
  const market = snapshot.markets.find((item) => item.ticker === ticker);
  if (!market) return;
  state.selectedTicker = ticker;
  state.marketMenuOpen = false;
  state.activeDeskView = "controls";
  renderAll(snapshot);
  el.marketPicker.value = ticker;
  el.strategyFocus.value = ticker;
  el.orderTicker.value = ticker;
  el.orderSide.value = side;
  el.orderAction.value = action;
  el.orderPrice.value = priceForOrder(market, side, action).toFixed(2);
  showToast(`${action.toUpperCase()} ${side.toUpperCase()} ticket staged.`);
}

function stageTerminalTicket(ticker, side, action) {
  const snapshot = currentSnapshot();
  if (!snapshot) return;
  const market = snapshot.markets.find((item) => item.ticker === ticker);
  if (!market) return;
  state.selectedTicker = ticker;
  state.simpleSide = side;
  state.simpleAction = action;
  state.activeDeskView = "window";
  renderAll(snapshot);
  showToast(`${action.toUpperCase()} ${side.toUpperCase()} loaded in Market Window.`);
}

function resetTerminalFilters() {
  state.terminalSearch = "";
  state.terminalLeague = "all";
  state.terminalVenue = "all";
  state.terminalMap = "all";
  state.terminalDuplicateMode = "all";
  state.terminalType = "all";
  state.terminalStatus = "all";
  state.terminalSignal = "all";
  state.terminalTime = "all";
  state.terminalSort = "volume";
  state.terminalMinVolume = "";
  state.terminalMaxSpread = "";
  state.terminalGameKey = "";
}

function terminalPresetPayload() {
  return {
    terminalSearch: state.terminalSearch,
    terminalLeague: state.terminalLeague,
    terminalVenue: state.terminalVenue,
    terminalMap: state.terminalMap,
    terminalDuplicateMode: state.terminalDuplicateMode,
    terminalType: state.terminalType,
    terminalStatus: state.terminalStatus,
    terminalSignal: state.terminalSignal,
    terminalTime: state.terminalTime,
    terminalSort: state.terminalSort,
    terminalMinVolume: state.terminalMinVolume,
    terminalMaxSpread: state.terminalMaxSpread,
  };
}

function applyTerminalPreset(payload = {}) {
  Object.entries(payload).forEach(([key, value]) => {
    if (key in state) {
      state[key] = value;
    }
  });
  state.terminalGameKey = "";
}

function applyTerminalQuickPreset(preset) {
  resetTerminalFilters();
  if (preset === "both") {
    state.terminalDuplicateMode = "both";
    state.terminalMap = "all";
    state.terminalSort = "volume";
  } else if (preset === "volume") {
    state.terminalMinVolume = "10000";
    state.terminalSort = "volume";
  } else if (preset === "ending") {
    state.terminalTime = "live_ending";
    state.terminalSignal = "live";
    state.terminalSort = "soon";
  } else if (preset === "day") {
    state.terminalTime = "day";
    state.terminalSort = "soon";
  } else if (preset === "edge") {
    state.terminalSignal = "edge";
    state.terminalSort = "edge";
  }
}

el.watchlistBody.addEventListener("click", (event) => {
  const row = event.target.closest("tr[data-ticker]");
  if (!row) return;
  selectTicker(row.dataset.ticker, false);
});

[el.activeBetsList, el.timingList].forEach((container) => {
  container.addEventListener("click", (event) => {
    const card = event.target.closest("[data-bet-ticker], [data-suggestion-ticker]");
    if (!card) return;
    selectTicker(card.dataset.betTicker || card.dataset.suggestionTicker);
  });
});

el.marketPicker.addEventListener("change", () => {
  selectTicker(el.marketPicker.value);
  el.strategyFocus.value = state.selectedTicker;
});

el.marketMenuToggle.addEventListener("click", () => {
  state.marketMenuOpen = !state.marketMenuOpen;
  const snapshot = currentSnapshot();
  if (snapshot) renderAll(snapshot);
});

el.marketMenuList.addEventListener("click", (event) => {
  const quickOrderButton = event.target.closest("[data-quick-order]");
  if (quickOrderButton) {
    stageQuickOrder(
      quickOrderButton.dataset.ticker,
      quickOrderButton.dataset.side,
      quickOrderButton.dataset.action
    );
    return;
  }
  const button = event.target.closest("[data-menu-ticker]");
  if (!button) return;
  state.marketMenuOpen = false;
  selectTicker(button.dataset.menuTicker);
});

el.marketFilterTabs.addEventListener("click", (event) => {
  const button = event.target.closest("[data-market-filter]");
  if (!button) return;
  state.marketFilter = button.dataset.marketFilter;
  if (state.marketFilter === "volume") {
    state.marketSort = "volume";
  }
  state.marketMenuOpen = true;
  const snapshot = currentSnapshot();
  if (snapshot) renderAll(snapshot);
});

el.marketSortTabs.addEventListener("click", (event) => {
  const button = event.target.closest("[data-market-sort]");
  if (!button) return;
  state.marketSort = button.dataset.marketSort;
  const snapshot = currentSnapshot();
  if (snapshot) renderAll(snapshot);
});

el.marketSearch.addEventListener("input", () => {
  state.marketSearch = el.marketSearch.value;
  state.marketMenuOpen = true;
  const snapshot = currentSnapshot();
  if (snapshot) renderAll(snapshot);
});

el.marketPresetTabs.addEventListener("click", (event) => {
  const button = event.target.closest("[data-market-preset]");
  if (!button) return;
  const preset = button.dataset.marketPreset;
  state.marketSearch = "";
  state.marketMenuOpen = false;
  if (preset === "volume") {
    state.marketFilter = "volume";
    state.marketSort = "volume";
  } else if (preset === "soon") {
    state.marketFilter = "near";
    state.marketSort = "soon";
  } else if (preset === "edge") {
    state.marketFilter = "all";
    state.marketSort = "edge";
  } else if (preset === "tight") {
    state.marketFilter = "tight";
    state.marketSort = "volume";
  } else if (preset === "favorites") {
    state.marketFilter = "favorites";
    state.marketSort = "volume";
  } else {
    state.marketFilter = "ready";
    state.marketSort = "volume";
  }
  state.activeDeskView = "window";
  const snapshot = currentSnapshot();
  if (snapshot) renderAll(snapshot);
});

el.terminalGameList.addEventListener("click", (event) => {
  const button = event.target.closest("[data-terminal-game]");
  if (!button) return;
  state.terminalGameKey = button.dataset.terminalGame;
  const snapshot = currentSnapshot();
  if (snapshot) renderAll(snapshot);
});

el.terminalMarketList.addEventListener("click", (event) => {
  const ticketButton = event.target.closest("[data-terminal-ticket]");
  if (ticketButton) {
    stageTerminalTicket(ticketButton.dataset.ticker, ticketButton.dataset.side, ticketButton.dataset.action);
    return;
  }
  const openButton = event.target.closest("[data-terminal-open]");
  if (openButton) {
    selectTicker(openButton.dataset.terminalOpen, true);
    return;
  }
  const marketButton = event.target.closest("[data-terminal-ticker]");
  if (!marketButton) return;
  selectTicker(marketButton.dataset.terminalTicker, false);
});

el.terminalSearch.addEventListener("input", () => {
  state.terminalSearch = el.terminalSearch.value;
  state.terminalGameKey = "";
  const snapshot = currentSnapshot();
  if (snapshot) renderAll(snapshot);
});

el.duplicateMarketToggle.addEventListener("click", (event) => {
  const button = event.target.closest("[data-duplicate-mode]");
  if (!button) return;
  state.terminalDuplicateMode = button.dataset.duplicateMode;
  if (state.terminalDuplicateMode === "both") {
    state.terminalMap = "all";
  }
  state.terminalGameKey = "";
  const snapshot = currentSnapshot();
  if (snapshot) renderAll(snapshot);
});

[
  [el.terminalLeagueFilter, "terminalLeague"],
  [el.terminalVenueFilter, "terminalVenue"],
  [el.terminalMapFilter, "terminalMap"],
  [el.terminalTypeFilter, "terminalType"],
  [el.terminalStatusFilter, "terminalStatus"],
  [el.terminalSignalFilter, "terminalSignal"],
  [el.terminalTimeFilter, "terminalTime"],
].forEach(([node, key]) => {
  node.addEventListener("change", () => {
    state[key] = node.value;
    state.terminalGameKey = "";
    const snapshot = currentSnapshot();
    if (snapshot) renderAll(snapshot);
  });
});

el.terminalSort.addEventListener("change", () => {
  state.terminalSort = el.terminalSort.value;
  const snapshot = currentSnapshot();
  if (snapshot) renderAll(snapshot);
});

[el.terminalMinVolume, el.terminalMaxSpread].forEach((node) => {
  node.addEventListener("input", () => {
    state.terminalMinVolume = el.terminalMinVolume.value;
    state.terminalMaxSpread = el.terminalMaxSpread.value;
    state.terminalGameKey = "";
    const snapshot = currentSnapshot();
    if (snapshot) renderAll(snapshot);
  });
});

el.terminalResetBtn.addEventListener("click", () => {
  resetTerminalFilters();
  const snapshot = currentSnapshot();
  if (snapshot) renderAll(snapshot);
});

el.terminalRefreshBtn.addEventListener("click", refreshMarkets);

el.terminalSavePresetBtn.addEventListener("click", () => {
  state.terminalSavedPreset = terminalPresetPayload();
  window.localStorage.setItem("kalshiScalpxrTerminalPreset", JSON.stringify(state.terminalSavedPreset));
  showToast("Terminal view saved.");
});

el.terminalLoadPresetBtn.addEventListener("click", () => {
  if (!state.terminalSavedPreset) {
    showToast("No saved terminal view yet.", true);
    return;
  }
  applyTerminalPreset(state.terminalSavedPreset);
  const snapshot = currentSnapshot();
  if (snapshot) renderAll(snapshot);
  showToast("Terminal view loaded.");
});

el.terminalQuickFilters.addEventListener("click", (event) => {
  const button = event.target.closest("[data-terminal-preset]");
  if (!button) return;
  applyTerminalQuickPreset(button.dataset.terminalPreset);
  const snapshot = currentSnapshot();
  if (snapshot) renderAll(snapshot);
});

el.uiModeToggle.addEventListener("click", (event) => {
  const button = event.target.closest("[data-ui-mode]");
  if (!button) return;
  state.uiMode = button.dataset.uiMode;
  window.localStorage.setItem("kalshiScalpxrUiMode", state.uiMode);
  const snapshot = currentSnapshot();
  if (snapshot) renderAll(snapshot);
});

el.volumeLeadersList.addEventListener("click", (event) => {
  const card = event.target.closest("[data-volume-ticker]");
  if (!card) return;
  selectTicker(card.dataset.volumeTicker);
});

el.simpleMarketList.addEventListener("click", (event) => {
  const card = event.target.closest("[data-simple-ticker]");
  if (!card) return;
  selectTicker(card.dataset.simpleTicker);
});

[el.favoritesList, el.alertList].forEach((container) => {
  container.addEventListener("click", (event) => {
    const card = event.target.closest("[data-simple-ticker]");
    if (!card) return;
    selectTicker(card.dataset.simpleTicker);
  });
});

el.simpleMarketWindow.addEventListener("click", (event) => {
  const venueSwitchButton = event.target.closest("[data-venue-switch-ticker]");
  if (venueSwitchButton) {
    selectTicker(venueSwitchButton.dataset.venueSwitchTicker, true);
    return;
  }
  const favoriteButton = event.target.closest("[data-favorite-toggle]");
  if (favoriteButton) {
    toggleFavorite(favoriteButton.dataset.favoriteToggle);
    const snapshot = currentSnapshot();
    if (snapshot) renderAll(snapshot);
    return;
  }
  const sideButton = event.target.closest("[data-simple-side]");
  if (sideButton) {
    state.simpleSide = sideButton.dataset.simpleSide;
    const snapshot = currentSnapshot();
    if (snapshot) renderAll(snapshot);
    return;
  }
  const actionButton = event.target.closest("[data-simple-action]");
  if (actionButton) {
    state.simpleAction = actionButton.dataset.simpleAction;
    const snapshot = currentSnapshot();
    if (snapshot) renderAll(snapshot);
    return;
  }
  const submitButton = event.target.closest("[data-simple-submit]");
  if (submitButton) {
    openTradeReview();
  }
});

el.simpleMarketWindow.addEventListener("input", (event) => {
  if (event.target.id !== "simple-order-quantity") return;
  state.simpleQuantity = Math.max(1, Math.min(50, Number(event.target.value || 1)));
});

el.arbMapList.addEventListener("click", (event) => {
  const card = event.target.closest("[data-arb-ticker]");
  if (!card) return;
  selectTicker(card.dataset.arbTicker);
});

el.deskTabs.addEventListener("click", (event) => {
  const button = event.target.closest("[data-desk-view]");
  if (!button) return;
  if (state.uiMode === "beginner" && button.hasAttribute("data-advanced-tab")) {
    state.uiMode = "advanced";
    window.localStorage.setItem("kalshiScalpxrUiMode", state.uiMode);
  }
  state.activeDeskView = button.dataset.deskView;
  renderDeskTabs();
});

el.tradeReviewCancel.addEventListener("click", () => {
  state.pendingSimpleOrder = null;
  el.tradeReviewModal.hidden = true;
});

el.tradeReviewConfirm.addEventListener("click", submitSimpleOrder);

el.tradeReviewModal.addEventListener("click", (event) => {
  if (event.target !== el.tradeReviewModal) return;
  state.pendingSimpleOrder = null;
  el.tradeReviewModal.hidden = true;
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

document.addEventListener("keydown", (event) => {
  const tag = document.activeElement?.tagName;
  const typing = ["INPUT", "SELECT", "TEXTAREA"].includes(tag);
  if (typing && event.key !== "Escape") {
    return;
  }
  if (event.key === "/") {
    event.preventDefault();
    state.activeDeskView = "terminal";
    renderDeskTabs();
    el.terminalSearch.focus();
  } else if (event.key.toLowerCase() === "g") {
    state.activeDeskView = "terminal";
    renderDeskTabs();
  } else if (event.key.toLowerCase() === "m") {
    state.activeDeskView = "window";
    renderDeskTabs();
  } else if (event.key.toLowerCase() === "o") {
    state.activeDeskView = "orders";
    renderDeskTabs();
  } else if (event.key.toLowerCase() === "y") {
    state.simpleSide = "yes";
    state.simpleAction = "buy";
    state.activeDeskView = "window";
    const snapshot = currentSnapshot();
    if (snapshot) renderAll(snapshot);
  } else if (event.key.toLowerCase() === "n") {
    state.simpleSide = "no";
    state.simpleAction = "buy";
    state.activeDeskView = "window";
    const snapshot = currentSnapshot();
    if (snapshot) renderAll(snapshot);
  } else if (event.key.toLowerCase() === "r") {
    refreshMarkets();
  } else if (event.key === "Escape") {
    state.marketMenuOpen = false;
    el.tradeReviewModal.hidden = true;
    const snapshot = currentSnapshot();
    if (snapshot) renderAll(snapshot);
  }
});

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
