/* ============================================================================
   RetailAI DSS — Core Application State, Interpretable AI Analytics Engine,
   Inventory CRUD, CSV Parser/Exporter, Purchase Order Workflow & Persistence
============================================================================ */

const STORAGE_KEY = "retailai_dss_state_v2";

function formatDateOffset(daysAgo) {
  const d = new Date();
  d.setDate(d.getDate() - daysAgo);
  return d.toISOString().slice(0, 10);
}

function buildSeededStore(storeId, name, location, owner, multiplier = 1) {
  const baseProducts = [
    {
      sku: "SKU-101",
      name: "Lucky Me! Pancit Canton Original (6-Pack)",
      category: "Instant Noodles",
      cost: 64,
      price: 78,
      stock: Math.round(7 * multiplier),
      leadTime: 2,
      supplier: "Victorias Wholesale Trading",
      history: [8, 9, 7, 10, 9, 11, 10, 12, 11, 13, 12, 14, 13, 15]
    },
    {
      sku: "SKU-104",
      name: "Bear Brand Fortified Powdered Milk 300g",
      category: "Dairy & Beverage",
      cost: 96,
      price: 115,
      stock: Math.round(9 * multiplier),
      leadTime: 2,
      supplier: "Negros FMCG Distributors",
      history: [5, 4, 6, 5, 5, 6, 6, 7, 6, 7, 7, 8, 7, 8]
    },
    {
      sku: "SKU-112",
      name: "Kopiko Brown Coffee Twin Pack (Bundle of 10)",
      category: "Coffee & Beverage",
      cost: 102,
      price: 122,
      stock: Math.round(11 * multiplier),
      leadTime: 2,
      supplier: "Negros FMCG Distributors",
      history: [6, 7, 6, 8, 7, 8, 9, 8, 9, 10, 9, 10, 11, 10]
    },
    {
      sku: "SKU-118",
      name: "Well-Milled Local Rice (5kg Retail Sack)",
      category: "Staple Grains",
      cost: 245,
      price: 285,
      stock: Math.round(24 * multiplier),
      leadTime: 2,
      supplier: "Victorias Rice Millers Coop",
      history: [6, 5, 7, 6, 6, 7, 6, 7, 6, 7, 7, 6, 7, 8]
    },
    {
      sku: "SKU-124",
      name: "Coca-Cola Mismo 290ml (Case of 12)",
      category: "Dairy & Beverage",
      cost: 175,
      price: 216,
      stock: Math.round(6 * multiplier),
      leadTime: 2,
      supplier: "Bacolod Beverage Depot",
      history: [4, 5, 4, 5, 6, 5, 6, 5, 6, 7, 6, 7, 8, 7]
    },
    {
      sku: "SKU-208",
      name: "Argentina Corned Beef 175g Can",
      category: "Canned Goods",
      cost: 37,
      price: 46,
      stock: Math.round(14 * multiplier),
      leadTime: 3,
      supplier: "Victorias Wholesale Trading",
      history: [3, 4, 3, 3, 4, 3, 4, 3, 4, 3, 4, 4, 3, 4]
    },
    {
      sku: "SKU-215",
      name: "Silver Swan Soy Sauce & Vinegar Value Pack",
      category: "Condiments",
      cost: 31,
      price: 39,
      stock: Math.round(26 * multiplier),
      leadTime: 3,
      supplier: "Victorias Wholesale Trading",
      history: [2, 3, 2, 3, 2, 3, 3, 2, 3, 3, 2, 3, 3, 2]
    },
    {
      sku: "SKU-224",
      name: "555 Sardines in Tomato Sauce 155g",
      category: "Canned Goods",
      cost: 21,
      price: 27,
      stock: Math.round(31 * multiplier),
      leadTime: 3,
      supplier: "Negros FMCG Distributors",
      history: [4, 3, 4, 3, 4, 3, 4, 3, 3, 4, 3, 4, 3, 3]
    },
    {
      sku: "SKU-231",
      name: "SkyFlakes Crackers Single Pack (Box of 10)",
      category: "Snacks & Biscuits",
      cost: 68,
      price: 85,
      stock: Math.round(18 * multiplier),
      leadTime: 3,
      supplier: "Victorias Wholesale Trading",
      history: [2, 2, 3, 2, 2, 3, 2, 3, 2, 2, 3, 2, 2, 3]
    },
    {
      sku: "SKU-319",
      name: "Red Paste Floor Wax 180g Can",
      category: "Household Care",
      cost: 52,
      price: 68,
      stock: Math.round(21 * multiplier),
      leadTime: 5,
      supplier: "Island Home Supplies",
      history: [1, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 0, 1, 0]
    },
    {
      sku: "SKU-326",
      name: "Specialty Scouring Steel Wool (Pack of 6)",
      category: "Household Care",
      cost: 38,
      price: 52,
      stock: Math.round(24 * multiplier),
      leadTime: 5,
      supplier: "Island Home Supplies",
      history: [0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 0, 1, 0, 0]
    }
  ];

  // Generate realistic 14-day sales transactions from history arrays
  const sales = [];
  let txnCounter = 1001;
  baseProducts.forEach(p => {
    const scaledHistory = p.history.map(v => Math.max(0, Math.round(v * multiplier)));
    p.history = scaledHistory;
    scaledHistory.forEach((qty, idx) => {
      if (qty > 0) {
        const daysAgo = 13 - idx;
        sales.push({
          id: `TXN-${txnCounter++}`,
          date: formatDateOffset(daysAgo),
          sku: p.sku,
          qty,
          unitPrice: p.price,
          total: qty * p.price,
          source: "Seeded CSV"
        });
      }
    });
  });

  // Sort sales newest first
  sales.sort((a, b) => (a.date < b.date ? 1 : -1));

  return {
    id: storeId,
    name,
    location,
    owner,
    aiConfig: {
      maWindow: 7,
      serviceZ: 1.65,
      coverageDays: 7
    },
    products: baseProducts.map(({ history, ...rest }) => rest),
    sales,
    purchaseOrders: [
      {
        poNumber: "PO-2026-0041",
        date: formatDateOffset(3),
        status: "Received",
        items: [
          { sku: "SKU-118", name: "Well-Milled Local Rice (5kg Retail Sack)", qty: 20, unitCost: 245, subtotal: 4900 }
        ],
        totalCost: 4900
      }
    ],
    activityLog: [
      { time: "Today, 08:15 AM", text: "AI Engine completed daily ABC classification & ROP check across all SKUs.", type: "info" },
      { time: "Yesterday, 06:40 PM", text: "Imported daily POS closing sales batch (CSV).", type: "sale" },
      { time: "3 days ago", text: "Received PO-2026-0041 (+20 sacks Well-Milled Rice).", type: "restock" }
    ],
    evaluations: [
      { date: formatDateOffset(1), func: 5, use: 5, rel: 4, notes: "Explainable restock alerts are very clear for daily store ordering." }
    ]
  };
}

function createInitialState() {
  return {
    session: {
      loggedIn: false,
      userName: "Elena M. Dela Cruz",
      role: "Business Owner",
      email: "owner@alingnenastore.ph"
    },
    activeStoreId: "aling-nena",
    activePage: "dashboard",
    stores: {
      "aling-nena": buildSeededStore(
        "aling-nena",
        "Aling Nena's Mini-Grocery",
        "Victorias City Public Market, 3rd District, Negros Occidental",
        "Elena M. Dela Cruz",
        1.0
      ),
      "mendoza": buildSeededStore(
        "mendoza",
        "Mendoza Sari-Sari & Variety Store",
        "Brgy. IV, Victorias City, Negros Occidental",
        "Roberto Mendoza",
        0.75
      ),
      "kuya-boy": buildSeededStore(
        "kuya-boy",
        "Kuya Boy Neighborhood Mart",
        "Brgy. Daan Banwa, Victorias City, Negros Occidental",
        "Danilo Villanueva",
        1.25
      )
    }
  };
}

let appState = loadState();
let invFilter = "ALL";
let selectedRecSkus = new Set();
let activeReplenishTab = "recommendations";

function loadState() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (parsed && parsed.stores && parsed.activeStoreId) return parsed;
    }
  } catch (e) {
    console.warn("Resetting local state:", e);
  }
  return createInitialState();
}

function saveState() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(appState));
  } catch (e) {
    console.warn("Unable to persist state:", e);
  }
}

function getStore() {
  return appState.stores[appState.activeStoreId];
}

function peso(amount) {
  return "₱" + Number(amount || 0).toLocaleString("en-PH", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2
  });
}

function showToast(message, variant = "ok") {
  const stack = document.getElementById("toast-stack");
  const el = document.createElement("div");
  el.className = `toast ${variant}`;
  el.textContent = message;
  stack.appendChild(el);
  setTimeout(() => el.remove(), 3800);
}

/* ============================================================================
   INTERPRETABLE AI ANALYTICS ENGINE
   - Computes 14-day daily sales series per SKU from actual sales ledger
   - Moving Average (3D / 7D / 14D)
   - Demand-Trend Detection (recent MA vs prior baseline)
   - Dynamic ABC / Pareto Classification by cumulative revenue share
   - Reorder Point (ROP) = (MA * LeadTime) + SafetyStock
============================================================================ */
function getLastNDates(n = 14) {
  const dates = [];
  for (let i = n - 1; i >= 0; i--) {
    dates.push(formatDateOffset(i));
  }
  return dates;
}

function computeStoreAnalytics(store) {
  const dates = getLastNDates(14);
  const { maWindow, serviceZ, coverageDays } = store.aiConfig;

  // Map daily unit sales per SKU
  const dailyMap = {};
  const revenueBySku = {};
  const unitsBySku = {};

  store.products.forEach(p => {
    dailyMap[p.sku] = {};
    dates.forEach(d => { dailyMap[p.sku][d] = 0; });
    revenueBySku[p.sku] = 0;
    unitsBySku[p.sku] = 0;
  });

  store.sales.forEach(tx => {
    if (dailyMap[tx.sku]) {
      if (dailyMap[tx.sku][tx.date] !== undefined) {
        dailyMap[tx.sku][tx.date] += Number(tx.qty);
      }
      revenueBySku[tx.sku] += Number(tx.total);
      unitsBySku[tx.sku] += Number(tx.qty);
    }
  });

  const totalRevenue = Object.values(revenueBySku).reduce((a, b) => a + b, 0) || 1;

  // Sort SKUs by descending revenue for true ABC Pareto ranking
  const sortedByRev = [...store.products].sort((a, b) => (revenueBySku[b.sku] || 0) - (revenueBySku[a.sku] || 0));

  let cumulativeShare = 0;
  const abcMap = {};
  sortedByRev.forEach(p => {
    const rev = revenueBySku[p.sku] || 0;
    const share = (rev / totalRevenue) * 100;
    let tier = "C";
    if (cumulativeShare < 72) tier = "A";
    else if (cumulativeShare < 92) tier = "B";
    cumulativeShare += share;
    abcMap[p.sku] = { tier, share, revenue: rev };
  });

  // Compute moving average, std dev, safety stock, ROP, trend, and recommendation per product
  const enriched = store.products.map(p => {
    const series = dates.map(d => dailyMap[p.sku][d] || 0);
    const win = Math.min(maWindow, series.length);
    const recentSlice = series.slice(series.length - win);
    const priorSlice = series.slice(0, Math.max(1, series.length - win));

    const maDaily = recentSlice.reduce((a, b) => a + b, 0) / recentSlice.length;
    const priorMa = priorSlice.reduce((a, b) => a + b, 0) / priorSlice.length;

    const trendPct = priorMa > 0 ? ((maDaily - priorMa) / priorMa) * 100 : (maDaily > 0 ? 15 : 0);
    const trendLabel = trendPct > 8 ? "Rising" : trendPct < -8 ? "Declining" : "Stable";

    // Sample standard deviation of daily demand for safety stock
    const variance = recentSlice.reduce((acc, v) => acc + Math.pow(v - maDaily, 2), 0) / recentSlice.length;
    const stdDev = Math.sqrt(variance);
    const safetyStock = Math.max(
      abcMap[p.sku].tier === "A" ? 3 : 1,
      Math.ceil(serviceZ * Math.max(stdDev, maDaily * 0.25) * Math.sqrt(p.leadTime))
    );

    const demandDuringLead = maDaily * p.leadTime;
    const rop = Math.max(2, Math.ceil(demandDuringLead + safetyStock));
    const daysLeft = maDaily > 0.05 ? p.stock / maDaily : 99;

    // Trend-adjusted order target
    const trendFactor = trendPct > 10 ? 1.15 : trendPct < -10 ? 0.85 : 1.0;
    const targetStock = Math.ceil(maDaily * (coverageDays + p.leadTime) * trendFactor + safetyStock);

    let status = "Healthy";
    let recommendedQty = 0;
    let explanation = "";

    if (abcMap[p.sku].tier === "C" && daysLeft > 25) {
      status = "Overstock";
      recommendedQty = 0;
      explanation = `Tier-C slow-mover averaging ${maDaily.toFixed(1)}/day with ~${Math.round(daysLeft)} days of stock left. Hold reorders to avoid tying up working capital.`;
    } else if (p.stock <= Math.ceil(rop * 0.65)) {
      status = "Critical";
      recommendedQty = Math.max(6, targetStock - p.stock);
      explanation = `CRITICAL: Stock (${p.stock}) is far below ROP (${rop}). At ${maDaily.toFixed(1)} units/day (${trendLabel.toLowerCase()} ${trendPct >= 0 ? "+" : ""}${trendPct.toFixed(0)}%), stockout is projected in ${daysLeft.toFixed(1)} days (less than ${p.leadTime}-day lead time).`;
    } else if (p.stock <= rop) {
      status = "Low";
      recommendedQty = Math.max(6, targetStock - p.stock);
      explanation = `Stock (${p.stock}) reached Reorder Point (${rop} = ${demandDuringLead.toFixed(1)} lead demand + ${safetyStock} safety). Tier-${abcMap[p.sku].tier} item should be ordered now to cover ${coverageDays} days.`;
    } else {
      status = "Healthy";
      recommendedQty = 0;
      explanation = `Healthy inventory (${p.stock} on hand vs. ${rop} ROP). Covers ~${daysLeft.toFixed(1)} days at ${maDaily.toFixed(1)}/day moving average. No restock needed today.`;
    }

    return {
      ...p,
      series,
      dates,
      unitsSold: unitsBySku[p.sku] || 0,
      revenue: abcMap[p.sku].revenue,
      revenueShare: abcMap[p.sku].share,
      abcTier: abcMap[p.sku].tier,
      maDaily,
      priorMa,
      trendPct,
      trendLabel,
      stdDev,
      safetyStock,
      demandDuringLead,
      rop,
      daysLeft,
      targetStock,
      status,
      recommendedQty,
      estOrderCost: recommendedQty * p.cost,
      explanation
    };
  });

  // Sort by urgency (Critical -> Low -> Healthy -> Overstock), then Tier A -> B -> C
  const urgencyRank = { Critical: 0, Low: 1, Healthy: 2, Overstock: 3 };
  enriched.sort((a, b) => {
    if (urgencyRank[a.status] !== urgencyRank[b.status]) return urgencyRank[a.status] - urgencyRank[b.status];
    return b.revenue - a.revenue;
  });

  return {
    dates,
    totalRevenue,
    enriched,
    criticalCount: enriched.filter(x => x.status === "Critical").length,
    lowCount: enriched.filter(x => x.status === "Critical" || x.status === "Low").length,
    overstockCount: enriched.filter(x => x.status === "Overstock").length,
    totalInventoryValue: enriched.reduce((s, x) => s + x.stock * x.cost, 0),
    pendingRestockCost: enriched.reduce((s, x) => s + x.estOrderCost, 0)
  };
}

/* ============================================================================
   AUTHENTICATION & NAVIGATION
============================================================================ */
function isOwner() {
  return appState.session.role === "Business Owner" || appState.session.role === "Store Owner";
}

function selectLoginRole(role, btn) {
  document.querySelectorAll(".role-pill").forEach(p => p.classList.remove("active"));
  btn.classList.add("active");
  document.getElementById("login-email").value =
    role === "Business Owner" ? "owner@alingnenastore.ph" : "staff@alingnenastore.ph";
  btn.dataset.selected = "true";
}

function handleLogin(e) {
  e.preventDefault();
  const activeRoleBtn = document.querySelector(".role-pill.active");
  const role = activeRoleBtn ? activeRoleBtn.dataset.role : "Business Owner";
  const storeId = document.getElementById("login-store").value;
  const email = document.getElementById("login-email").value;

  appState.activeStoreId = storeId;
  appState.session = {
    loggedIn: true,
    role,
    email,
    userName: role === "Business Owner" ? appState.stores[storeId].owner : "Authorized Store Staff"
  };
  saveState();
  bootApplication();
  showToast(`Signed in as ${appState.session.userName} (${role})`);
}

function handleLogout() {
  appState.session.loggedIn = false;
  saveState();
  document.getElementById("app-shell").classList.add("hidden");
  document.getElementById("auth-screen").classList.remove("hidden");
  showToast("Signed out of RetailAI DSS.");
}

const PAGE_META = {
  dashboard: ["Executive Dashboard", "Overview of historical sales velocity, product movement, and restock priorities"],
  sales: ["Sales Data Management", "End-of-day sales encoding, multi-item daily tally, and historical CSV import"],
  inventory: ["Product Inventory Monitoring", "Real-time stock levels, product movement status, and supplier lead times"],
  analytics: ["Sales Patterns & Demand Trend Analysis", "Frequently purchased products, purchasing patterns, and ABC Pareto ranking"],
  notifications: ["Low-Stock Notifications", "Automated shortage alerts and slow-moving overstock warnings"],
  replenishment: ["AI-Assisted Replenishment Recommendations", "Explainable Reorder-Point (ROP) engine and supplier restock orders"],
  settings: ["System Settings & Pilot Evaluation", "Store profile, local database controls, and ISO/IEC 25010 evaluation"]
};

function navigateTo(pageId) {
  appState.activePage = pageId;
  saveState();

  document.querySelectorAll(".module-page").forEach(p => p.classList.remove("active"));
  const target = document.getElementById(`page-${pageId}`);
  if (target) target.classList.add("active");

  document.querySelectorAll(".nav-item").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.page === pageId);
  });

  const [title, sub] = PAGE_META[pageId] || PAGE_META.dashboard;
  document.getElementById("topbar-title").textContent = title;
  document.getElementById("topbar-subtitle").textContent = `${getStore().name} — ${sub}`;
  document.getElementById("sidebar").classList.remove("mobile-open");

  renderAll();
}

function switchStore(storeId) {
  appState.activeStoreId = storeId;
  if (appState.session.role === "Store Owner") {
    appState.session.userName = appState.stores[storeId].owner;
  }
  selectedRecSkus.clear();
  saveState();
  updateShellChrome();
  renderAll();
  showToast(`Switched workspace to ${getStore().name}`);
}

function handleGlobalSearch(query) {
  if (!query.trim()) return;
  document.getElementById("inv-search").value = query;
  if (appState.activePage !== "inventory") {
    navigateTo("inventory");
  } else {
    renderInventoryPage();
  }
}

function toggleNotifications() {
  document.getElementById("notif-popover").classList.toggle("open");
}

function closeModal(id) {
  document.getElementById(id).classList.remove("open");
}

/* ============================================================================
   INTERACTIVE SVG DEMAND CHART (HOVER TOOLTIPS + MOVING AVERAGE + ROP)
============================================================================ */
function renderInteractiveChart(containerId, tooltipId, skuFilter, maWin) {
  const store = getStore();
  const analytics = computeStoreAnalytics(store);
  const dates = analytics.dates;

  let series = [];
  let ropVal = 20;
  let titlePrefix = "All Tier-A Fast-Movers";

  if (skuFilter === "ALL") {
    const tierA = analytics.enriched.filter(x => x.abcTier === "A");
    series = dates.map((_, idx) => tierA.reduce((s, p) => s + p.series[idx], 0));
    ropVal = Math.round(tierA.reduce((s, p) => s + p.rop, 0) / Math.max(1, tierA.length) * 2.2);
  } else {
    const prod = analytics.enriched.find(x => x.sku === skuFilter) || analytics.enriched[0];
    series = prod ? prod.series : dates.map(() => 0);
    ropVal = prod ? prod.rop : 10;
    titlePrefix = prod ? prod.name : "";
  }

  const maSeries = series.map((_, i) => {
    const start = Math.max(0, i - maWin + 1);
    const slice = series.slice(start, i + 1);
    return slice.reduce((a, b) => a + b, 0) / slice.length;
  });

  const w = 720;
  const h = 235;
  const padL = 42;
  const padR = 24;
  const padT = 22;
  const padB = 34;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;
  const maxVal = Math.max(...series, ropVal, 8) * 1.18;

  const yPos = v => padT + plotH - (v / maxVal) * plotH;
  const stepX = plotW / series.length;
  const ropY = yPos(ropVal);

  let gridLines = "";
  for (let i = 0; i <= 4; i++) {
    const val = (maxVal / 4) * i;
    const y = yPos(val);
    gridLines += `<line x1="${padL}" y1="${y}" x2="${w - padR}" y2="${y}" stroke="#E2E8F0" stroke-dasharray="3 3" />`;
    gridLines += `<text x="${padL - 8}" y="${y + 4}" text-anchor="end" font-size="10" fill="#94A3B8">${Math.round(val)}</text>`;
  }

  let bars = "";
  let linePts = [];
  let dots = "";

  series.forEach((v, i) => {
    const barW = Math.min(26, stepX * 0.52);
    const cx = padL + i * stepX + stepX / 2;
    const x = cx - barW / 2;
    const by = yPos(v);
    const bh = Math.max(2, padT + plotH - by);
    const shortDate = dates[i].slice(5);

    bars += `<rect class="chart-bar" data-idx="${i}" x="${x}" y="${by}" width="${barW}" height="${bh}" rx="4" fill="#60A5FA" style="cursor:pointer; transition:fill 0.12s;" />`;
    bars += `<text x="${cx}" y="${h - 10}" text-anchor="middle" font-size="10" fill="#64748B">${shortDate}</text>`;

    const my = yPos(maSeries[i]);
    linePts.push(`${cx},${my}`);
    dots += `<circle class="chart-dot" data-idx="${i}" cx="${cx}" cy="${my}" r="4.5" fill="#059669" stroke="#FFFFFF" stroke-width="2" style="cursor:pointer;" />`;
  });

  const container = document.getElementById(containerId);
  container.innerHTML = `
    <svg viewBox="0 0 ${w} ${h}" width="100%" height="240" style="display:block; background:#F8FAFC; border-radius:12px; border:1px solid #E2E8F0;">
      ${gridLines}
      <line x1="${padL}" y1="${ropY}" x2="${w - padR}" y2="${ropY}" stroke="#D97706" stroke-width="1.8" stroke-dasharray="6 4" />
      <rect x="${w - padR - 118}" y="${ropY - 19}" width="118" height="16" rx="4" fill="#FFFBEB" stroke="#FDE68A" />
      <text x="${w - padR - 59}" y="${ropY - 8}" text-anchor="middle" font-size="10" font-weight="700" fill="#B45309">ROP Trigger: ${ropVal}</text>
      ${bars}
      <polyline fill="none" stroke="#059669" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" points="${linePts.join(" ")}" />
      ${dots}
    </svg>
  `;

  // Wire hover tooltip
  const tooltip = document.getElementById(tooltipId);
  const svgEl = container.querySelector("svg");
  svgEl.querySelectorAll(".chart-bar, .chart-dot").forEach(node => {
    node.addEventListener("mouseenter", evt => {
      const idx = Number(node.dataset.idx);
      tooltip.innerHTML = `
        <strong>${dates[idx]}</strong> (${titlePrefix})<br/>
        Actual Sold: <strong>${series[idx]} units</strong><br/>
        ${maWin}-Day Moving Avg: <strong>${maSeries[idx].toFixed(1)} units/day</strong><br/>
        ROP Threshold: <strong>${ropVal} units</strong>
      `;
      tooltip.style.display = "block";
    });
    node.addEventListener("mousemove", evt => {
      const rect = container.getBoundingClientRect();
      tooltip.style.left = Math.min(rect.width - 210, Math.max(8, evt.clientX - rect.left + 12)) + "px";
      tooltip.style.top = Math.max(8, evt.clientY - rect.top - 78) + "px";
    });
    node.addEventListener("mouseleave", () => {
      tooltip.style.display = "none";
    });
  });
}

/* ============================================================================
   RENDERERS FOR ALL 6 SYSTEM MODULES
============================================================================ */
function updateShellChrome() {
  const store = getStore();
  const analytics = computeStoreAnalytics(store);

  document.getElementById("sidebar-store-select").value = store.id;
  document.getElementById("user-display-name").textContent = appState.session.userName;
  document.getElementById("user-display-role").textContent = appState.session.role;
  const initials = appState.session.userName.split(" ").map(x => x[0]).join("").slice(0, 2).toUpperCase();
  document.getElementById("user-avatar").textContent = initials || "SO";

  document.getElementById("nav-sales-count").textContent = store.sales.length;
  document.getElementById("nav-sku-count").textContent = store.products.length;
  document.getElementById("nav-notif-count").textContent = analytics.lowCount;
  document.getElementById("nav-alert-count").textContent = analytics.lowCount;
  document.getElementById("topbar-notif-badge").textContent = analytics.lowCount;
  document.getElementById("po-count-badge").textContent = store.purchaseOrders.length;

  // Enforce RBAC visibility on Settings nav & AI config controls
  const settingsNav = document.querySelector('.nav-item[data-page="settings"]');
  if (settingsNav) settingsNav.style.display = isOwner() ? "flex" : "none";
  ["ai-ma-window", "ai-service-level", "ai-coverage-days"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.disabled = !isOwner();
  });

  // Populate notification popover
  const notifList = document.getElementById("notif-list");
  const alertItems = analytics.enriched.filter(x => x.status === "Critical" || x.status === "Low");
  if (alertItems.length === 0) {
    notifList.innerHTML = `<div style="padding:20px; text-align:center; color:var(--text-muted); font-size:13px;">All inventory levels are currently above Reorder Point.</div>`;
  } else {
    notifList.innerHTML = alertItems.map(item => `
      <div class="notif-item" onclick="toggleNotifications(); openAiInspector('${item.sku}')">
        <span class="badge ${item.status === "Critical" ? "badge-critical" : "badge-low"}">${item.status}</span>
        <div>
          <div style="font-weight:700; font-size:12px;">${item.name}</div>
          <div style="font-size:11px; color:var(--text-secondary);">Stock: ${item.stock} ≤ ROP ${item.rop} • Order +${item.recommendedQty} units</div>
        </div>
      </div>
    `).join("");
  }
}

function renderDashboardPage() {
  const store = getStore();
  const analytics = computeStoreAnalytics(store);

  const todayDate = formatDateOffset(0);
  const todayRevenue = store.sales.filter(s => s.date === todayDate).reduce((a, b) => a + b.total, 0);

  document.getElementById("dash-kpis").innerHTML = `
    <div class="kpi-card">
      <div class="kpi-top">
        <span class="kpi-label">14-Day Gross Revenue</span>
        <div class="kpi-icon blue"><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="1" x2="12" y2="23"/><path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/></svg></div>
      </div>
      <div class="kpi-val">${peso(analytics.totalRevenue)}</div>
      <div class="kpi-foot"><span class="kpi-trend-up">Today: ${peso(todayRevenue)}</span> • ${store.sales.length} txns</div>
    </div>

    <div class="kpi-card">
      <div class="kpi-top">
        <span class="kpi-label">Low-Stock / ROP Alerts</span>
        <div class="kpi-icon rose"><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg></div>
      </div>
      <div class="kpi-val">${analytics.lowCount} SKUs</div>
      <div class="kpi-foot"><span class="kpi-trend-down">${analytics.criticalCount} Critical</span> • ${analytics.overstockCount} Overstock Hold</div>
    </div>

    <div class="kpi-card">
      <div class="kpi-top">
        <span class="kpi-label">Inventory Asset Value</span>
        <div class="kpi-icon emerald"><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/></svg></div>
      </div>
      <div class="kpi-val">${peso(analytics.totalInventoryValue)}</div>
      <div class="kpi-foot">${store.products.length} Active SKUs monitored</div>
    </div>

    <div class="kpi-card">
      <div class="kpi-top">
        <span class="kpi-label">Recommended Restock Budget</span>
        <div class="kpi-icon amber"><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="9" cy="21" r="1"/><circle cx="20" cy="21" r="1"/><path d="M1 1h4l2.68 13.39a2 2 0 0 0 2 1.61h9.72a2 2 0 0 0 2-1.61L23 6H6"/></svg></div>
      </div>
      <div class="kpi-val">${peso(analytics.pendingRestockCost)}</div>
      <div class="kpi-foot">For ${store.aiConfig.coverageDays}-day stock coverage target</div>
    </div>
  `;

  // Populate Dashboard Chart SKU dropdown
  const dashSelect = document.getElementById("dash-chart-sku");
  const prevVal = dashSelect.value || "ALL";
  dashSelect.innerHTML = `<option value="ALL">All Tier-A Fast-Movers</option>` +
    analytics.enriched.map(p => `<option value="${p.sku}">${p.sku} — ${p.name}</option>`).join("");
  dashSelect.value = prevVal;
  renderDashboardChart();

  // ABC Summary Panel
  const tiers = ["A", "B", "C"].map(t => {
    const items = analytics.enriched.filter(x => x.abcTier === t);
    const share = items.reduce((s, x) => s + x.revenueShare, 0);
    return { t, count: items.length, share };
  });

  const tierMeta = {
    A: { label: "Tier A — Fast-Moving Essentials", color: "var(--brand)", bg: "var(--brand-soft)", desc: "High revenue share. Strictly protect against stockouts." },
    B: { label: "Tier B — Moderate Movers", color: "var(--emerald)", bg: "var(--emerald-soft)", desc: "Steady demand. Standard weekly replenishment cycle." },
    C: { label: "Tier C — Slow-Moving Goods", color: "var(--amber)", bg: "var(--amber-soft)", desc: "Low turnover. Restock conservatively to save cash." }
  };

  document.getElementById("dash-abc-summary").innerHTML = tiers.map(x => `
    <div style="background:${tierMeta[x.t].bg}; border-left:4px solid ${tierMeta[x.t].color}; padding:12px 14px; border-radius:10px; margin-bottom:12px;">
      <div style="display:flex; justify-content:space-between; font-weight:700; font-size:12px; color:${tierMeta[x.t].color};">
        <span>${tierMeta[x.t].label}</span>
        <span>${x.share.toFixed(1)}% Rev (${x.count} SKUs)</span>
      </div>
      <div style="height:6px; background:rgba(15,23,42,0.08); border-radius:99px; margin:7px 0 6px; overflow:hidden;">
        <div style="height:100%; width:${Math.min(100, x.share)}%; background:${tierMeta[x.t].color}; border-radius:99px;"></div>
      </div>
      <div style="font-size:11px; color:var(--text-secondary);">${tierMeta[x.t].desc}</div>
    </div>
  `).join("");

  // Priority Urgent Queue
  const urgent = analytics.enriched.filter(x => x.status === "Critical" || x.status === "Low").slice(0, 6);
  const urgentBody = document.getElementById("dash-urgent-tbody");
  if (urgent.length === 0) {
    urgentBody.innerHTML = `<tr><td colspan="5" style="text-align:center; color:var(--emerald); padding:28px; font-weight:600;">✓ All products are comfortably stocked above their Reorder Points!</td></tr>`;
  } else {
    urgentBody.innerHTML = urgent.map(p => `
      <tr>
        <td>
          <strong>${p.name}</strong>
          <div style="font-size:11px; color:var(--text-muted);">${p.sku} • ${p.maDaily.toFixed(1)}/day (${p.trendLabel})</div>
        </td>
        <td><span class="badge badge-${p.abcTier.toLowerCase()}">Tier ${p.abcTier}</span></td>
        <td>
          <span class="badge ${p.status === "Critical" ? "badge-critical" : "badge-low"}">${p.stock} / ${p.rop} ROP</span>
        </td>
        <td><strong style="color:var(--brand);">+${p.recommendedQty} units</strong> <span style="font-size:11px; color:var(--text-muted);">(${peso(p.estOrderCost)})</span></td>
        <td>
          <div style="display:flex; gap:6px;">
            <button class="btn btn-outline btn-sm" onclick="openAiInspector('${p.sku}')">Why?</button>
            <button class="btn btn-emerald btn-sm" onclick="quickCreateSinglePo('${p.sku}')">Order</button>
          </div>
        </td>
      </tr>
    `).join("");
  }

  // Activity feed
  document.getElementById("dash-activity-feed").innerHTML = store.activityLog.slice(0, 6).map(a => `
    <div style="padding:10px 12px; background:var(--bg-subtle); border:1px solid var(--border); border-radius:9px;">
      <div style="font-size:12px; font-weight:600; color:var(--text-primary);">${a.text}</div>
      <div style="font-size:11px; color:var(--text-muted); margin-top:2px;">${a.time}</div>
    </div>
  `).join("");
}

function renderDashboardChart() {
  const sku = document.getElementById("dash-chart-sku").value || "ALL";
  const win = Number(document.getElementById("dash-chart-window").value) || 7;
  renderInteractiveChart("dash-chart-svg", "dash-chart-tooltip", sku, win);
}

/* ============================================================================
   PAGE 2: SALES DATA MANAGEMENT (MANUAL POS + REAL CSV UPLOAD/EXPORT)
============================================================================ */
function renderSalesPage() {
  const store = getStore();
  const skuSelect = document.getElementById("sale-sku");
  const curSku = skuSelect.value;
  skuSelect.innerHTML = store.products.map(p => `<option value="${p.sku}">${p.sku} — ${p.name} (Stock: ${p.stock})</option>`).join("");
  if (curSku && store.products.some(p => p.sku === curSku)) skuSelect.value = curSku;

  const dateInput = document.getElementById("sale-date");
  if (!dateInput.value) dateInput.value = formatDateOffset(0);
  const tallyDate = document.getElementById("tally-date");
  if (tallyDate && !tallyDate.value) tallyDate.value = formatDateOffset(0);
  updateSalePreview();

  // Render Multi-Item Daily Tally rows
  const tallyBody = document.getElementById("daily-tally-tbody");
  if (tallyBody) {
    tallyBody.innerHTML = store.products.map(p => `
      <tr>
        <td><strong>${p.name}</strong> <span style="font-size:11px; color:var(--text-muted);">(${p.sku})</span></td>
        <td><strong>${p.stock}</strong> units</td>
        <td>${peso(p.price)}</td>
        <td><input type="number" min="0" value="0" data-tally-sku="${p.sku}" class="input" style="width:110px; padding:6px 10px;" /></td>
      </tr>
    `).join("");
  }

  const q = (document.getElementById("sales-search").value || "").toLowerCase();
  const prodMap = Object.fromEntries(store.products.map(p => [p.sku, p]));

  const filtered = store.sales.filter(tx => {
    const pName = (prodMap[tx.sku]?.name || "").toLowerCase();
    return !q || tx.sku.toLowerCase().includes(q) || pName.includes(q) || tx.date.includes(q) || tx.id.toLowerCase().includes(q);
  });

  document.getElementById("sales-ledger-summary").textContent =
    `Showing ${filtered.length} of ${store.sales.length} transactions • Total Value: ${peso(filtered.reduce((s, x) => s + x.total, 0))}`;

  document.getElementById("sales-ledger-tbody").innerHTML = filtered.slice(0, 60).map(tx => {
    const prod = prodMap[tx.sku];
    return `
      <tr>
        <td><code>${tx.id}</code></td>
        <td>${tx.date}</td>
        <td>
          <strong>${prod ? prod.name : tx.sku}</strong>
          <div style="font-size:11px; color:var(--text-muted);">${tx.sku}</div>
        </td>
        <td><strong>${tx.qty}</strong></td>
        <td>${peso(tx.unitPrice)}</td>
        <td><strong>${peso(tx.total)}</strong></td>
        <td><span class="badge ${tx.source.includes("CSV") ? "badge-a" : "badge-b"}">${tx.source}</span></td>
        <td>
          ${isOwner()
            ? `<button class="btn btn-danger-outline btn-sm" onclick="voidSaleTransaction('${tx.id}')">Void</button>`
            : `<span style="font-size:11px; color:var(--text-muted);">Owner only</span>`}
        </td>
      </tr>
    `;
  }).join("");
}

function updateSalePreview() {
  const store = getStore();
  const sku = document.getElementById("sale-sku").value;
  const qty = Number(document.getElementById("sale-qty").value) || 0;
  const prod = store.products.find(p => p.sku === sku);
  if (!prod) return;
  document.getElementById("sale-total-preview").value = peso(qty * prod.price);
  document.getElementById("sale-stock-hint").textContent = `Available Stock: ${prod.stock} units • Unit Price: ${peso(prod.price)}`;
}

function addSaleRecord(sku, qty, date, source = "Manual POS") {
  const store = getStore();
  const prod = store.products.find(p => p.sku === sku);
  if (!prod) return false;

  const actualQty = Math.max(1, Number(qty));
  prod.stock = Math.max(0, prod.stock - actualQty);

  const txId = `TXN-${Math.floor(10000 + Math.random() * 90000)}`;
  store.sales.unshift({
    id: txId,
    date,
    sku: prod.sku,
    qty: actualQty,
    unitPrice: prod.price,
    total: actualQty * prod.price,
    source
  });
  store.activityLog.unshift({
    time: "Just now",
    text: `Recorded sale: ${actualQty}× ${prod.name} (${peso(actualQty * prod.price)}) via ${source}.`,
    type: "sale"
  });
  saveState();
  return true;
}

function submitDailyTally() {
  const date = document.getElementById("tally-date").value || formatDateOffset(0);
  const inputs = document.querySelectorAll("input[data-tally-sku]");
  let recorded = 0;
  inputs.forEach(inp => {
    const qty = parseInt(inp.value, 10) || 0;
    if (qty > 0) {
      if (addSaleRecord(inp.dataset.tallySku, qty, date, "Daily Tally")) recorded++;
      inp.value = "0";
    }
  });
  if (recorded > 0) {
    renderAll();
    showToast(`Saved end-of-day tally for ${recorded} product(s). Analytics & ROP updated!`);
  } else {
    showToast("Enter at least 1 unit sold in the tally table before saving.", "warn");
  }
}

function submitManualSale(e) {
  e.preventDefault();
  const sku = document.getElementById("sale-sku").value;
  const qty = document.getElementById("sale-qty").value;
  const date = document.getElementById("sale-date").value;
  if (addSaleRecord(sku, qty, date, "Manual Entry")) {
    renderAll();
    showToast("Sales record saved! Stock deducted and AI moving average recalculated.");
  }
}

function openQuickSaleModal() {
  const store = getStore();
  document.getElementById("qs-sku").innerHTML = store.products.map(p => `<option value="${p.sku}">${p.sku} — ${p.name} (Stock: ${p.stock})</option>`).join("");
  document.getElementById("qs-date").value = formatDateOffset(0);
  document.getElementById("quick-sale-modal").classList.add("open");
}

function submitQuickSaleModal(e) {
  e.preventDefault();
  const sku = document.getElementById("qs-sku").value;
  const qty = document.getElementById("qs-qty").value;
  const date = document.getElementById("qs-date").value;
  if (addSaleRecord(sku, qty, date, "Quick POS")) {
    closeModal("quick-sale-modal");
    renderAll();
    showToast("Quick POS sale recorded and AI analytics refreshed!");
  }
}

function voidSaleTransaction(txId) {
  const store = getStore();
  const idx = store.sales.findIndex(s => s.id === txId);
  if (idx === -1) return;
  const tx = store.sales[idx];
  const prod = store.products.find(p => p.sku === tx.sku);
  if (prod) prod.stock += tx.qty;
  store.sales.splice(idx, 1);
  store.activityLog.unshift({
    time: "Just now",
    text: `Voided ${tx.id} (+${tx.qty} units returned to ${tx.sku}).`,
    type: "warn"
  });
  saveState();
  renderAll();
  showToast(`Voided ${tx.id} and restored ${tx.qty} units to inventory.`, "warn");
}

function downloadSampleCsv() {
  const today = formatDateOffset(0);
  const csv = [
    "date,sku,quantity",
    `${today},SKU-101,8`,
    `${today},SKU-104,5`,
    `${today},SKU-112,7`,
    `${today},SKU-208,3`
  ].join("\n");
  triggerFileDownload("retailai_sales_template.csv", csv, "text/csv");
  showToast("Downloaded sample sales CSV template.");
}

function handleCsvFileSelect(e) {
  const file = e.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = ev => {
    const lines = ev.target.result.split(/\r?\n/).map(l => l.trim()).filter(Boolean);
    let imported = 0;
    lines.forEach((line, idx) => {
      if (idx === 0 && line.toLowerCase().includes("sku")) return;
      const parts = line.split(",").map(s => s.trim());
      if (parts.length >= 3) {
        const [date, sku, qtyStr] = parts;
        const qty = parseInt(qtyStr, 10);
        if (date && sku && qty > 0 && addSaleRecord(sku, qty, date, "CSV Upload")) {
          imported++;
        }
      }
    });
    e.target.value = "";
    renderAll();
    if (imported > 0) {
      showToast(`Imported ${imported} sales transactions from ${file.name}!`);
    } else {
      showToast("No valid matching SKUs found. Use format: date,sku,quantity", "err");
    }
  };
  reader.readAsText(file);
}

function importSampleBatchSales() {
  const today = formatDateOffset(0);
  const sample = [
    ["SKU-101", 6], ["SKU-104", 4], ["SKU-112", 5],
    ["SKU-118", 3], ["SKU-124", 4], ["SKU-208", 2]
  ];
  sample.forEach(([sku, qty]) => addSaleRecord(sku, qty, today, "Batch CSV"));
  renderAll();
  showToast("Imported daily store POS batch (6 SKU lines). AI ROP alerts updated!");
}

function exportSalesLedgerCsv() {
  const store = getStore();
  const rows = ["txn_id,date,sku,quantity,unit_price,total,source"];
  store.sales.forEach(s => rows.push(`${s.id},${s.date},${s.sku},${s.qty},${s.unitPrice},${s.total},"${s.source}"`));
  triggerFileDownload(`${store.id}_sales_ledger.csv`, rows.join("\n"), "text/csv");
  showToast("Exported sales ledger CSV.");
}

function exportInventoryCsv() {
  const store = getStore();
  const analytics = computeStoreAnalytics(store);
  const rows = ["sku,name,category,abc_tier,stock,rop,ma_daily,status,unit_cost,selling_price"];
  analytics.enriched.forEach(p => {
    rows.push(`${p.sku},"${p.name}","${p.category}",${p.abcTier},${p.stock},${p.rop},${p.maDaily.toFixed(2)},${p.status},${p.cost},${p.price}`);
  });
  triggerFileDownload(`${store.id}_inventory_report.csv`, rows.join("\n"), "text/csv");
  showToast("Exported live inventory & ROP report CSV.");
}

function triggerFileDownload(filename, content, mime) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

/* ============================================================================
   PAGE 3: PRODUCTS & INVENTORY CATALOG (FULL CRUD)
============================================================================ */
function setInventoryFilter(filter, btn) {
  invFilter = filter;
  document.querySelectorAll("#inv-filter-pills .pill").forEach(p => p.classList.remove("active"));
  btn.classList.add("active");
  renderInventoryPage();
}

function renderInventoryPage() {
  const store = getStore();
  const analytics = computeStoreAnalytics(store);

  document.getElementById("inv-kpis").innerHTML = `
    <div class="kpi-card">
      <div class="kpi-label">Total Active SKUs</div>
      <div class="kpi-val">${store.products.length}</div>
      <div class="kpi-foot">Tier A: ${analytics.enriched.filter(x => x.abcTier === "A").length} • Tier B: ${analytics.enriched.filter(x => x.abcTier === "B").length} • Tier C: ${analytics.enriched.filter(x => x.abcTier === "C").length}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Total Stock Cost Valuation</div>
      <div class="kpi-val">${peso(analytics.totalInventoryValue)}</div>
      <div class="kpi-foot">Working capital invested in current stock</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Below Reorder Point</div>
      <div class="kpi-val" style="color:var(--rose);">${analytics.lowCount} SKUs</div>
      <div class="kpi-foot">${analytics.criticalCount} critical items needing immediate PO</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Slow-Moving / Overstock</div>
      <div class="kpi-val" style="color:var(--violet);">${analytics.overstockCount} SKUs</div>
      <div class="kpi-foot">AI recommends holding reorders</div>
    </div>
  `;

  // Category dropdown
  const catSel = document.getElementById("inv-cat-filter");
  const curCat = catSel.value || "ALL";
  const cats = [...new Set(store.products.map(p => p.category))].sort();
  catSel.innerHTML = `<option value="ALL">All Categories</option>` + cats.map(c => `<option value="${c}">${c}</option>`).join("");
  catSel.value = curCat;

  const q = (document.getElementById("inv-search").value || "").toLowerCase();

  const filtered = analytics.enriched.filter(p => {
    if (invFilter === "A" && p.abcTier !== "A") return false;
    if (invFilter === "B" && p.abcTier !== "B") return false;
    if (invFilter === "C" && p.abcTier !== "C") return false;
    if (invFilter === "LOW" && !(p.status === "Critical" || p.status === "Low")) return false;
    if (invFilter === "OVERSTOCK" && p.status !== "Overstock") return false;
    if (curCat !== "ALL" && p.category !== curCat) return false;
    if (q && !p.name.toLowerCase().includes(q) && !p.sku.toLowerCase().includes(q)) return false;
    return true;
  });

  document.getElementById("inventory-tbody").innerHTML = filtered.map(p => {
    const pct = Math.min(100, Math.round((p.stock / Math.max(1, p.rop * 1.8)) * 100));
    const barColor = p.status === "Critical" ? "var(--rose)" : p.status === "Low" ? "var(--amber)" : p.status === "Overstock" ? "var(--violet)" : "var(--emerald)";
    const statusCls = p.status === "Critical" ? "badge-critical" : p.status === "Low" ? "badge-low" : p.status === "Overstock" ? "badge-overstock" : "badge-healthy";

    return `
      <tr>
        <td>
          <strong>${p.name}</strong>
          <div style="font-size:11px; color:var(--text-muted);">${p.sku} • ${p.supplier || "Local Wholesale"}</div>
        </td>
        <td>${p.category}</td>
        <td><span class="badge badge-${p.abcTier.toLowerCase()}">Tier ${p.abcTier} (${p.revenueShare.toFixed(1)}%)</span></td>
        <td>
          <div><strong>${p.stock}</strong> units <span style="font-size:11px; color:var(--text-muted);">/ ROP ${p.rop}</span></div>
          <div class="stock-bar-wrap"><div class="stock-bar-fill" style="width:${pct}%; background:${barColor};"></div></div>
        </td>
        <td>
          ${isOwner() ? `<div>Cost: ${peso(p.cost)}</div>` : `<div style="font-size:11px; color:var(--text-muted);">Cost: Restricted</div>`}
          <div style="font-size:11px; color:var(--emerald); font-weight:600;">Sell: ${peso(p.price)}</div>
        </td>
        <td>${p.leadTime} days</td>
        <td><span class="badge ${statusCls}">${p.status}</span></td>
        <td>
          <div style="display:flex; gap:6px; flex-wrap:wrap;">
            ${isOwner()
              ? `<button class="btn btn-soft btn-sm" onclick="openAdjustModal('${p.sku}')">± Stock</button>
                 <button class="btn btn-outline btn-sm" onclick="openProductModal('${p.sku}')">Edit</button>
                 <button class="btn btn-danger-outline btn-sm" onclick="deleteProduct('${p.sku}')">✕</button>`
              : `<button class="btn btn-outline btn-sm" onclick="openAiInspector('${p.sku}')">View Movement</button>`}
          </div>
        </td>
      </tr>
    `;
  }).join("");
}

function openProductModal(sku = null) {
  const store = getStore();
  const titleEl = document.getElementById("product-modal-title");
  document.getElementById("prod-edit-sku").value = sku || "";
  const skuInput = document.getElementById("prod-sku");

  if (sku) {
    const p = store.products.find(x => x.sku === sku);
    if (!p) return;
    titleEl.textContent = `Edit Product — ${p.sku}`;
    skuInput.value = p.sku;
    skuInput.readOnly = true;
    document.getElementById("prod-name").value = p.name;
    document.getElementById("prod-category").value = p.category;
    document.getElementById("prod-cost").value = p.cost;
    document.getElementById("prod-price").value = p.price;
    document.getElementById("prod-stock").value = p.stock;
    document.getElementById("prod-lead").value = p.leadTime;
    document.getElementById("prod-supplier").value = p.supplier || "Victorias Wholesale Trading";
  } else {
    titleEl.textContent = "Add New Product SKU";
    skuInput.readOnly = false;
    skuInput.value = `SKU-${Math.floor(400 + Math.random() * 500)}`;
    document.getElementById("prod-name").value = "";
    document.getElementById("prod-cost").value = "40";
    document.getElementById("prod-price").value = "52";
    document.getElementById("prod-stock").value = "20";
    document.getElementById("prod-lead").value = "2";
    document.getElementById("prod-supplier").value = "Victorias Wholesale Trading";
  }
  document.getElementById("product-modal").classList.add("open");
}

function saveProductForm(e) {
  e.preventDefault();
  const store = getStore();
  const editSku = document.getElementById("prod-edit-sku").value;
  const payload = {
    sku: document.getElementById("prod-sku").value.trim().toUpperCase(),
    name: document.getElementById("prod-name").value.trim(),
    category: document.getElementById("prod-category").value,
    cost: Number(document.getElementById("prod-cost").value),
    price: Number(document.getElementById("prod-price").value),
    stock: Number(document.getElementById("prod-stock").value),
    leadTime: Number(document.getElementById("prod-lead").value),
    supplier: document.getElementById("prod-supplier").value.trim()
  };

  if (editSku) {
    const idx = store.products.findIndex(p => p.sku === editSku);
    if (idx !== -1) store.products[idx] = payload;
    showToast(`Updated product ${payload.name}.`);
  } else {
    if (store.products.some(p => p.sku === payload.sku)) {
      showToast(`SKU ${payload.sku} already exists!`, "err");
      return;
    }
    store.products.push(payload);
    store.activityLog.unshift({ time: "Just now", text: `Added new product SKU: ${payload.name} (${payload.stock} units).`, type: "info" });
    showToast(`Added ${payload.name} to inventory catalog.`);
  }
  saveState();
  closeModal("product-modal");
  renderAll();
}

function deleteProduct(sku) {
  const store = getStore();
  const prod = store.products.find(p => p.sku === sku);
  if (!prod) return;
  if (!confirm(`Delete "${prod.name}" (${sku}) from catalog?`)) return;
  store.products = store.products.filter(p => p.sku !== sku);
  saveState();
  renderAll();
  showToast(`Deleted ${prod.name} from catalog.`, "warn");
}

function openAdjustModal(sku) {
  const store = getStore();
  const prod = store.products.find(p => p.sku === sku);
  if (!prod) return;
  document.getElementById("adj-sku").value = sku;
  document.getElementById("adj-product-info").innerHTML =
    `<strong>${prod.name}</strong> (${prod.sku})<br/>Current Stock on Hand: <strong>${prod.stock} units</strong>`;
  document.getElementById("adj-qty").value = 24;
  document.getElementById("adjust-modal").classList.add("open");
}

function saveStockAdjustment(e) {
  e.preventDefault();
  const store = getStore();
  const sku = document.getElementById("adj-sku").value;
  const type = document.getElementById("adj-type").value;
  const qty = Number(document.getElementById("adj-qty").value);
  const reason = document.getElementById("adj-reason").value;
  const prod = store.products.find(p => p.sku === sku);
  if (!prod) return;

  if (type === "add") prod.stock += qty;
  else if (type === "sub") prod.stock = Math.max(0, prod.stock - qty);
  else prod.stock = Math.max(0, qty);

  store.activityLog.unshift({
    time: "Just now",
    text: `Stock update (${prod.sku}): ${type === "add" ? "+" + qty : type === "sub" ? "-" + qty : "=" + qty} units (${reason}).`,
    type: "restock"
  });

  saveState();
  closeModal("adjust-modal");
  renderAll();
  showToast(`Updated stock for ${prod.name}. New balance: ${prod.stock} units.`);
}

/* ============================================================================
   PAGE 4: SALES PATTERNS, DEMAND TRENDS & ABC PARETO ANALYTICS
============================================================================ */
function renderAnalyticsPage() {
  const store = getStore();
  const analytics = computeStoreAnalytics(store);

  const skuSel = document.getElementById("ana-sku-select");
  const curSku = skuSel.value || "ALL";
  skuSel.innerHTML = `<option value="ALL">All Tier-A Fast-Moving Goods (Aggregated)</option>` +
    analytics.enriched.map(p => `<option value="${p.sku}">${p.sku} — ${p.name} (Tier ${p.abcTier})</option>`).join("");
  skuSel.value = curSku;

  const win = Number(document.getElementById("ana-window-select").value) || 7;
  renderInteractiveChart("ana-chart-svg", "ana-chart-tooltip", skuSel.value, win);

  // Frequently Purchased Products (Product Movement Ranking)
  const topFrequent = [...analytics.enriched].sort((a, b) => b.unitsSold - a.unitsSold).slice(0, 6);
  const maxUnits = topFrequent[0]?.unitsSold || 1;
  const freqEl = document.getElementById("ana-frequent-list");
  if (freqEl) {
    freqEl.innerHTML = topFrequent.map((p, idx) => {
      const moveLabel = p.abcTier === "A" ? "Fast-Moving" : p.abcTier === "B" ? "Moderate" : "Slow-Moving";
      const pct = Math.round((p.unitsSold / maxUnits) * 100);
      return `
        <div style="margin-bottom:12px;">
          <div style="display:flex; justify-content:space-between; align-items:center; font-size:12px; margin-bottom:4px;">
            <span><strong>#${idx + 1} ${p.name}</strong> <span class="badge badge-${p.abcTier.toLowerCase()}" style="margin-left:4px;">${moveLabel}</span></span>
            <strong>${p.unitsSold} units</strong>
          </div>
          <div style="height:7px; background:#E2E8F0; border-radius:99px; overflow:hidden;">
            <div style="height:100%; width:${pct}%; background:var(--brand); border-radius:99px;"></div>
          </div>
        </div>
      `;
    }).join("");
  }

  // ABC Matrix
  const abcHtml = ["A", "B", "C"].map(t => {
    const list = analytics.enriched.filter(x => x.abcTier === t);
    const rev = list.reduce((s, x) => s + x.revenue, 0);
    const share = (rev / analytics.totalRevenue) * 100;
    const invVal = list.reduce((s, x) => s + x.stock * x.cost, 0);
    const badgeCls = `badge-${t.toLowerCase()}`;
    return `
      <div style="display:flex; justify-content:space-between; align-items:center; padding:12px 14px; border:1px solid var(--border); border-radius:10px; margin-bottom:10px; background:var(--bg-subtle);">
        <div>
          <span class="badge ${badgeCls}">CLASS ${t}</span>
          <div style="font-size:13px; font-weight:700; margin-top:4px;">${list.length} Products • ${peso(rev)} Revenue</div>
          <div style="font-size:11px; color:var(--text-muted);">Inventory Asset Value: ${peso(invVal)}</div>
        </div>
        <div style="text-align:right;">
          <div style="font-size:20px; font-weight:800; color:var(--text-primary);">${share.toFixed(1)}%</div>
          <div style="font-size:11px; color:var(--text-muted);">of total sales</div>
        </div>
      </div>
    `;
  }).join("");
  document.getElementById("ana-abc-matrix").innerHTML = abcHtml;

  // Category Breakdown
  const catMap = {};
  analytics.enriched.forEach(p => {
    catMap[p.category] = (catMap[p.category] || 0) + p.revenue;
  });
  const catEntries = Object.entries(catMap).sort((a, b) => b[1] - a[1]);
  const topCatRev = catEntries[0]?.[1] || 1;

  document.getElementById("ana-category-bars").innerHTML = catEntries.map(([cat, rev]) => {
    const wPct = Math.round((rev / topCatRev) * 100);
    const share = ((rev / analytics.totalRevenue) * 100).toFixed(1);
    return `
      <div style="margin-bottom:13px;">
        <div style="display:flex; justify-content:space-between; font-size:12px; margin-bottom:4px;">
          <strong>${cat}</strong>
          <span>${peso(rev)} <span style="color:var(--text-muted);">(${share}%)</span></span>
        </div>
        <div style="height:8px; background:#E2E8F0; border-radius:99px; overflow:hidden;">
          <div style="height:100%; width:${wPct}%; background:linear-gradient(90deg, #2563EB, #0D9488); border-radius:99px;"></div>
        </div>
      </div>
    `;
  }).join("");

  // Trend Leaderboard Table
  document.getElementById("ana-trend-tbody").innerHTML = analytics.enriched.map(p => {
    const maxS = Math.max(...p.series, 1);
    const sparkBars = p.series.map(v => {
      const hPx = Math.max(3, Math.round((v / maxS) * 24));
      return `<span style="display:inline-block; width:5px; height:${hPx}px; background:${p.trendLabel === "Rising" ? "#059669" : p.trendLabel === "Declining" ? "#E11D48" : "#3B82F6"}; border-radius:2px; margin-right:2px; vertical-align:bottom;"></span>`;
    }).join("");

    const trendBadge = p.trendLabel === "Rising"
      ? `<span class="badge badge-healthy">↑ +${p.trendPct.toFixed(1)}% Rising</span>`
      : p.trendLabel === "Declining"
      ? `<span class="badge badge-critical">↓ ${p.trendPct.toFixed(1)}% Declining</span>`
      : `<span class="badge badge-a">→ ${p.trendPct >= 0 ? "+" : ""}${p.trendPct.toFixed(1)}% Stable</span>`;

    return `
      <tr>
        <td><strong>${p.name}</strong><div style="font-size:11px; color:var(--text-muted);">${p.sku}</div></td>
        <td><span class="badge badge-${p.abcTier.toLowerCase()}">Tier ${p.abcTier}</span></td>
        <td><strong>${p.unitsSold}</strong> units</td>
        <td>${p.revenueShare.toFixed(1)}%</td>
        <td><strong>${p.maDaily.toFixed(2)}</strong> / day</td>
        <td>${trendBadge}</td>
        <td><div style="height:26px; display:flex; align-items:flex-end;">${sparkBars}</div></td>
      </tr>
    `;
  }).join("");
}

/* ============================================================================
   PAGE 5: EXPLAINABLE AI REPLENISHMENT & PURCHASE ORDERS
============================================================================ */
function updateAiConfig() {
  const store = getStore();
  store.aiConfig.maWindow = Number(document.getElementById("ai-ma-window").value);
  store.aiConfig.serviceZ = Number(document.getElementById("ai-service-level").value);
  store.aiConfig.coverageDays = Number(document.getElementById("ai-coverage-days").value);
  saveState();
  renderAll();
  showToast(`AI Engine updated: ${store.aiConfig.maWindow}-day MA, ${store.aiConfig.coverageDays}-day coverage target.`);
}

function switchReplenishTab(tab) {
  activeReplenishTab = tab;
  document.getElementById("subtab-rec").classList.toggle("active", tab === "recommendations");
  document.getElementById("subtab-po").classList.toggle("active", tab === "pos");
  document.getElementById("rep-tab-recommendations").style.display = tab === "recommendations" ? "block" : "none";
  document.getElementById("rep-tab-pos").style.display = tab === "pos" ? "block" : "none";
}

function renderReplenishmentPage() {
  const store = getStore();
  const analytics = computeStoreAnalytics(store);

  document.getElementById("ai-ma-window").value = String(store.aiConfig.maWindow);
  document.getElementById("ai-service-level").value = String(store.aiConfig.serviceZ);
  document.getElementById("ai-coverage-days").value = String(store.aiConfig.coverageDays);

  // Render AI Recommendations Table
  document.getElementById("rep-tbody").innerHTML = analytics.enriched.map(p => {
    const statusCls = p.status === "Critical" ? "badge-critical" : p.status === "Low" ? "badge-low" : p.status === "Overstock" ? "badge-overstock" : "badge-healthy";
    const checked = selectedRecSkus.has(p.sku) ? "checked" : "";
    const disabled = p.recommendedQty <= 0 ? "disabled" : "";

    return `
      <tr>
        <td><input type="checkbox" ${checked} ${disabled} onchange="toggleRecSelection('${p.sku}', this.checked)" /></td>
        <td>
          <strong>${p.name}</strong>
          <div style="margin-top:3px;">
            <span class="badge badge-${p.abcTier.toLowerCase()}">Tier ${p.abcTier}</span>
            <span style="font-size:11px; color:var(--text-muted); margin-left:4px;">${p.sku} • Lead ${p.leadTime}d</span>
          </div>
        </td>
        <td>
          <span class="badge ${statusCls}">${p.stock} on hand / ${p.rop} ROP</span>
        </td>
        <td><strong>${p.daysLeft > 40 ? "40+ days" : p.daysLeft.toFixed(1) + " days"}</strong></td>
        <td>
          ${p.recommendedQty > 0
            ? `<strong style="color:var(--brand); font-size:14px;">+${p.recommendedQty} units</strong><div style="font-size:11px; color:var(--text-muted);">Est. ${peso(p.estOrderCost)}</div>`
            : `<span style="color:var(--text-muted); font-weight:600;">0 units (${p.status === "Overstock" ? "Hold" : "OK"})</span>`}
        </td>
        <td><div style="font-size:12px; color:var(--text-secondary); max-width:340px;">${p.explanation}</div></td>
        <td>
          <div style="display:flex; gap:6px;">
            <button class="btn btn-outline btn-sm" onclick="openAiInspector('${p.sku}')">Inspect AI</button>
            ${p.recommendedQty > 0 ? `<button class="btn btn-emerald btn-sm" onclick="quickCreateSinglePo('${p.sku}')">Order</button>` : ""}
          </div>
        </td>
      </tr>
    `;
  }).join("");

  // Render Purchase Orders Table
  const poBody = document.getElementById("po-tbody");
  if (store.purchaseOrders.length === 0) {
    poBody.innerHTML = `<tr><td colspan="6" style="text-align:center; padding:24px; color:var(--text-muted);">No Purchase Orders generated yet.</td></tr>`;
  } else {
    poBody.innerHTML = store.purchaseOrders.map(po => `
      <tr>
        <td><strong>${po.poNumber}</strong></td>
        <td>${po.date}</td>
        <td>${po.items.map(i => `${i.qty}× ${i.name}`).join("<br/>")}</td>
        <td><strong>${peso(po.totalCost)}</strong></td>
        <td><span class="badge ${po.status === "Received" ? "badge-healthy" : "badge-low"}">${po.status}</span></td>
        <td>
          <div style="display:flex; gap:6px;">
            <button class="btn btn-outline btn-sm" onclick="openPoSlipModal('${po.poNumber}')">View / Print</button>
            ${po.status !== "Received" ? `<button class="btn btn-emerald btn-sm" onclick="receivePurchaseOrder('${po.poNumber}')">✓ Mark Received</button>` : ""}
          </div>
        </td>
      </tr>
    `).join("");
  }
}

function toggleRecSelection(sku, isChecked) {
  if (isChecked) selectedRecSkus.add(sku);
  else selectedRecSkus.delete(sku);
}

function selectAllRecommended() {
  const analytics = computeStoreAnalytics(getStore());
  selectedRecSkus.clear();
  analytics.enriched.filter(p => p.recommendedQty > 0).forEach(p => selectedRecSkus.add(p.sku));
  renderReplenishmentPage();
  showToast(`Selected ${selectedRecSkus.size} SKUs recommended for restocking.`);
}

function toggleAllRecCheckboxes(checked) {
  const analytics = computeStoreAnalytics(getStore());
  selectedRecSkus.clear();
  if (checked) {
    analytics.enriched.filter(p => p.recommendedQty > 0).forEach(p => selectedRecSkus.add(p.sku));
  }
  renderReplenishmentPage();
}

function createPurchaseOrderFromSelected() {
  const store = getStore();
  const analytics = computeStoreAnalytics(store);
  let targetSkus = [...selectedRecSkus];
  if (targetSkus.length === 0) {
    targetSkus = analytics.enriched.filter(p => p.recommendedQty > 0).map(p => p.sku);
  }
  if (targetSkus.length === 0) {
    showToast("All SKUs are healthy—no restock items needed right now.", "warn");
    return;
  }

  const items = targetSkus.map(sku => {
    const p = analytics.enriched.find(x => x.sku === sku);
    return {
      sku: p.sku,
      name: p.name,
      qty: p.recommendedQty,
      unitCost: p.cost,
      subtotal: p.recommendedQty * p.cost
    };
  });

  const poNum = `PO-2026-${String(store.purchaseOrders.length + 42).padStart(4, "0")}`;
  const totalCost = items.reduce((s, i) => s + i.subtotal, 0);

  store.purchaseOrders.unshift({
    poNumber: poNum,
    date: formatDateOffset(0),
    status: "Pending Delivery",
    items,
    totalCost
  });
  store.activityLog.unshift({
    time: "Just now",
    text: `Generated ${poNum} for ${items.length} SKU(s) totaling ${peso(totalCost)}.`,
    type: "restock"
  });

  selectedRecSkus.clear();
  saveState();
  renderAll();
  switchReplenishTab("pos");
  openPoSlipModal(poNum);
  showToast(`Created Purchase Order ${poNum} (${items.length} items).`);
}

function quickCreateSinglePo(sku) {
  selectedRecSkus.clear();
  selectedRecSkus.add(sku);
  createPurchaseOrderFromSelected();
}

function receivePurchaseOrder(poNumber) {
  const store = getStore();
  const po = store.purchaseOrders.find(x => x.poNumber === poNumber);
  if (!po || po.status === "Received") return;

  po.items.forEach(item => {
    const prod = store.products.find(p => p.sku === item.sku);
    if (prod) prod.stock += item.qty;
  });
  po.status = "Received";
  store.activityLog.unshift({
    time: "Just now",
    text: `Received ${po.poNumber} — stock quantities automatically added to inventory.`,
    type: "restock"
  });

  saveState();
  renderAll();
  showToast(`Marked ${po.poNumber} as Received! Inventory levels updated.`);
}

function openAiInspector(sku) {
  const store = getStore();
  const analytics = computeStoreAnalytics(store);
  const p = analytics.enriched.find(x => x.sku === sku);
  if (!p) return;

  document.getElementById("ai-modal-title").textContent = `Explainable AI Audit — ${p.name}`;
  document.getElementById("ai-modal-body").innerHTML = `
    <div style="display:flex; gap:8px; flex-wrap:wrap; margin-bottom:14px;">
      <span class="badge badge-${p.abcTier.toLowerCase()}">ABC Tier ${p.abcTier} (${p.revenueShare.toFixed(1)}% Revenue Share)</span>
      <span class="badge ${p.status === "Critical" ? "badge-critical" : p.status === "Low" ? "badge-low" : "badge-healthy"}">Status: ${p.status}</span>
      <span class="badge badge-a">Trend: ${p.trendLabel} (${p.trendPct >= 0 ? "+" : ""}${p.trendPct.toFixed(1)}%)</span>
    </div>

    <div class="formula-card">
      <div><strong>1. Moving-Average Demand (${store.aiConfig.maWindow}-Day Window):</strong></div>
      <div>&nbsp;&nbsp;&nbsp;MA_daily = <span class="formula-highlight">${p.maDaily.toFixed(2)} units/day</span> (Prior baseline: ${p.priorMa.toFixed(2)} units/day)</div>
      <div style="margin-top:8px;"><strong>2. Lead-Time Demand &amp; Safety Stock Buffer (Z = ${store.aiConfig.serviceZ}):</strong></div>
      <div>&nbsp;&nbsp;&nbsp;Demand_during_lead = ${p.maDaily.toFixed(2)} × ${p.leadTime} days = <span class="formula-highlight">${p.demandDuringLead.toFixed(1)} units</span></div>
      <div>&nbsp;&nbsp;&nbsp;Safety_Stock = <span class="formula-highlight">${p.safetyStock} units</span></div>
      <div style="margin-top:8px;"><strong>3. Computed Reorder Point (ROP):</strong></div>
      <div>&nbsp;&nbsp;&nbsp;ROP = ceil(${p.demandDuringLead.toFixed(1)} + ${p.safetyStock}) = <span class="formula-highlight">${p.rop} units</span></div>
      <div style="margin-top:8px;"><strong>4. Stock Comparison &amp; Replenishment Output:</strong></div>
      <div>&nbsp;&nbsp;&nbsp;Current On-Hand (${p.stock}) ${p.stock <= p.rop ? "≤" : ">"} ROP (${p.rop}) → Recommended Order: <span class="formula-highlight">+${p.recommendedQty} units (${peso(p.estOrderCost)})</span></div>
    </div>

    <div style="background:var(--bg-subtle); border:1px solid var(--border); padding:14px; border-radius:10px; font-size:13px;">
      <strong>Plain-Language Explanation for Store Owner:</strong><br/>
      <span style="color:var(--text-secondary);">${p.explanation}</span>
    </div>
  `;

  const restockBtn = document.getElementById("ai-modal-restock-btn");
  if (p.recommendedQty > 0) {
    restockBtn.style.display = "inline-flex";
    restockBtn.onclick = () => {
      closeModal("ai-modal");
      quickCreateSinglePo(p.sku);
    };
  } else {
    restockBtn.style.display = "none";
  }

  document.getElementById("ai-modal").classList.add("open");
}

function openPoSlipModal(poNumber) {
  const store = getStore();
  const po = store.purchaseOrders.find(x => x.poNumber === poNumber);
  if (!po) return;

  document.getElementById("po-modal-title").textContent = `Supplier Restock Purchase Order — ${po.poNumber}`;
  document.getElementById("po-modal-body").innerHTML = `
    <div style="display:flex; justify-content:space-between; border-bottom:2px solid #0F172A; padding-bottom:14px; margin-bottom:16px;">
      <div>
        <h2 style="font-size:18px; font-weight:800;">${store.name}</h2>
        <div style="font-size:12px; color:var(--text-secondary);">${store.location}</div>
        <div style="font-size:12px; color:var(--text-secondary);">Prepared by: ${appState.session.userName}</div>
      </div>
      <div style="text-align:right;">
        <div style="font-size:16px; font-weight:800; color:var(--brand);">${po.poNumber}</div>
        <div style="font-size:12px; color:var(--text-secondary);">Date: ${po.date}</div>
        <span class="badge ${po.status === "Received" ? "badge-healthy" : "badge-low"}">${po.status}</span>
      </div>
    </div>
    <table class="sys-table" style="border:1px solid var(--border);">
      <thead>
        <tr>
          <th>SKU</th>
          <th>Product Description</th>
          <th>Order Qty</th>
          <th>Unit Cost</th>
          <th>Subtotal</th>
        </tr>
      </thead>
      <tbody>
        ${po.items.map(i => `
          <tr>
            <td><code>${i.sku}</code></td>
            <td><strong>${i.name}</strong></td>
            <td><strong>${i.qty}</strong></td>
            <td>${peso(i.unitCost)}</td>
            <td><strong>${peso(i.subtotal)}</strong></td>
          </tr>
        `).join("")}
      </tbody>
    </table>
    <div style="text-align:right; margin-top:16px; font-size:16px; font-weight:800;">
      Total Estimated Purchase Cost: <span style="color:var(--brand);">${peso(po.totalCost)}</span>
    </div>
  `;
  document.getElementById("po-modal").classList.add("open");
}

/* ============================================================================
   PAGE 6: SETTINGS, BACKUP & ISO/IEC 25010 PILOT FEEDBACK
============================================================================ */
function renderSettingsPage() {
  const store = getStore();
  document.getElementById("set-store-name").value = store.name;
  document.getElementById("set-store-loc").value = store.location;
  document.getElementById("set-owner-name").value = store.owner;
  document.getElementById("settings-db-stats").textContent =
    `${store.products.length} Products • ${store.sales.length} Sales Records • ${store.purchaseOrders.length} Purchase Orders`;

  const evals = store.evaluations || [];
  const mean = evals.length
    ? evals.reduce((s, e) => s + (e.func + e.use + e.rel) / 3, 0) / evals.length
    : 4.8;
  document.getElementById("iso-mean-badge").textContent = `Mean Rating: ${mean.toFixed(2)} / 5.00 (${evals.length} response${evals.length === 1 ? "" : "s"})`;

  document.getElementById("iso-history").innerHTML = evals.map(ev => `
    <div style="background:var(--bg-subtle); border:1px solid var(--border); padding:10px 14px; border-radius:8px; font-size:12px;">
      <strong>${ev.date}</strong> — Functional: ${ev.func}/5 • Usability: ${ev.use}/5 • Reliability: ${ev.rel}/5
      ${ev.notes ? `<div style="color:var(--text-secondary); margin-top:3px;">"${ev.notes}"</div>` : ""}
    </div>
  `).join("");
}

function saveStoreSettings(e) {
  e.preventDefault();
  const store = getStore();
  store.name = document.getElementById("set-store-name").value.trim();
  store.location = document.getElementById("set-store-loc").value.trim();
  store.owner = document.getElementById("set-owner-name").value.trim();
  if (appState.session.role === "Store Owner") {
    appState.session.userName = store.owner;
  }
  saveState();
  updateShellChrome();
  renderAll();
  showToast("Store profile updated.");
}

function exportFullBackupJson() {
  const store = getStore();
  triggerFileDownload(`${store.id}_retailai_backup.json`, JSON.stringify(store, null, 2), "application/json");
  showToast("Exported complete JSON database backup.");
}

function resetCurrentStoreDataset() {
  if (!confirm("Reset this store's inventory, sales, and POs back to the seeded representative dataset?")) return;
  const fresh = createInitialState();
  appState.stores[appState.activeStoreId] = fresh.stores[appState.activeStoreId];
  saveState();
  renderAll();
  showToast("Restored seeded retail dataset.", "warn");
}

function submitIsoEvaluation(e) {
  e.preventDefault();
  const store = getStore();
  store.evaluations.unshift({
    date: formatDateOffset(0),
    func: Number(document.getElementById("iso-func").value),
    use: Number(document.getElementById("iso-use").value),
    rel: Number(document.getElementById("iso-rel").value),
    notes: document.getElementById("iso-notes").value.trim()
  });
  document.getElementById("iso-notes").value = "";
  saveState();
  renderSettingsPage();
  showToast("Recorded ISO/IEC 25010 pilot evaluation response!");
}

/* ============================================================================
   BOOT & MASTER RENDER
============================================================================ */
function renderNotificationsPage() {
  const store = getStore();
  const analytics = computeStoreAnalytics(store);
  const alerts = analytics.enriched.filter(x => x.status !== "Healthy");

  const kpiEl = document.getElementById("notif-kpis");
  if (kpiEl) {
    kpiEl.innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">Critical Stockout Risks</div>
        <div class="kpi-val" style="color:var(--rose);">${analytics.criticalCount}</div>
        <div class="kpi-foot">Stock far below ROP — order immediately</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Low-Stock / At ROP</div>
        <div class="kpi-val" style="color:var(--amber);">${analytics.lowCount - analytics.criticalCount}</div>
        <div class="kpi-foot">Reached reorder trigger threshold</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Overstock / Slow-Mover Alerts</div>
        <div class="kpi-val" style="color:var(--violet);">${analytics.overstockCount}</div>
        <div class="kpi-foot">Hold reordering to protect working capital</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Healthy Stocked SKUs</div>
        <div class="kpi-val" style="color:var(--emerald);">${analytics.enriched.length - alerts.length}</div>
        <div class="kpi-foot">Adequate stock above safety buffer</div>
      </div>
    `;
  }

  const listEl = document.getElementById("notif-page-list");
  if (!listEl) return;
  if (alerts.length === 0) {
    listEl.innerHTML = `<div style="text-align:center; padding:28px; color:var(--emerald); font-weight:600;">✓ Zero active alerts! Every product is safely stocked.</div>`;
    return;
  }

  listEl.innerHTML = alerts.map(p => {
    const borderCol = p.status === "Critical" ? "var(--rose)" : p.status === "Low" ? "var(--amber)" : "var(--violet)";
    const badgeCls = p.status === "Critical" ? "badge-critical" : p.status === "Low" ? "badge-low" : "badge-overstock";
    return `
      <div style="border:1px solid var(--border); border-left:4px solid ${borderCol}; border-radius:12px; padding:16px 18px; display:flex; justify-content:space-between; align-items:center; gap:16px; flex-wrap:wrap; background:var(--bg-subtle);">
        <div style="max-width:740px;">
          <div style="display:flex; gap:8px; align-items:center; margin-bottom:4px;">
            <span class="badge ${badgeCls}">${p.status.toUpperCase()}</span>
            <span class="badge badge-${p.abcTier.toLowerCase()}">Tier ${p.abcTier}</span>
            <strong style="font-size:14px;">${p.name} (${p.sku})</strong>
          </div>
          <div style="font-size:13px; color:var(--text-secondary);">${p.explanation}</div>
        </div>
        <div style="display:flex; gap:8px;">
          <button class="btn btn-outline btn-sm" onclick="openAiInspector('${p.sku}')">Inspect AI Math</button>
          ${p.recommendedQty > 0 && isOwner() ? `<button class="btn btn-emerald btn-sm" onclick="quickCreateSinglePo('${p.sku}')">Order +${p.recommendedQty}</button>` : ""}
        </div>
      </div>
    `;
  }).join("");
}

function renderAll() {
  updateShellChrome();
  renderDashboardPage();
  renderSalesPage();
  renderInventoryPage();
  renderAnalyticsPage();
  renderNotificationsPage();
  renderReplenishmentPage();
  renderSettingsPage();
}

function bootApplication() {
  if (appState.session.loggedIn) {
    document.getElementById("auth-screen").classList.add("hidden");
    document.getElementById("app-shell").classList.remove("hidden");
    updateShellChrome();
    navigateTo(appState.activePage || "dashboard");
  } else {
    document.getElementById("auth-screen").classList.remove("hidden");
    document.getElementById("app-shell").classList.add("hidden");
  }
}

// Drag-and-drop CSV highlight wiring
window.addEventListener("DOMContentLoaded", () => {
  const dz = document.getElementById("csv-dropzone");
  if (dz) {
    dz.addEventListener("dragover", e => { e.preventDefault(); dz.classList.add("dragover"); });
    dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
    dz.addEventListener("drop", e => {
      e.preventDefault();
      dz.classList.remove("dragover");
      if (e.dataTransfer.files.length) {
        handleCsvFileSelect({ target: { files: e.dataTransfer.files } });
      }
    });
  }
  bootApplication();
});
