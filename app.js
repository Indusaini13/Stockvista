const LOGIN_KEY = "stockvista_logged_in";
const THEME_KEY = "stockvista_theme";
const DEFAULT_THEME = "dark";

document.addEventListener("DOMContentLoaded", () => {
  // Apply saved preferences before the page becomes interactive.
  applySavedTheme();
  setupThemeButtons();

  const pageName = getCurrentPageName();
  if (pageName !== "login") {
    protectPage();
    setupLogout();
  } else {
    setupLogin();
  }

  if (pageName === "index") {
    loadDashboardData();
  }

  if (pageName === "users") {
    loadStockTable();
  }

  if (pageName === "analytics") {
    loadAnalytics();
  }
});

function getCurrentPageName() {
  const fileName = window.location.pathname.split("/").pop() || "index.html";
  return fileName.replace(".html", "");
}

function protectPage() {
  const isLoggedIn = localStorage.getItem(LOGIN_KEY) === "true";
  if (!isLoggedIn) {
    window.location.href = "./login.html";
  }
}

function setupLogin() {
  const isLoggedIn = localStorage.getItem(LOGIN_KEY) === "true";
  if (isLoggedIn) {
    window.location.href = "./index.html";
    return;
  }

  const loginForm = document.getElementById("loginForm");
  if (!loginForm) return;

  loginForm.addEventListener("submit", (event) => {
    event.preventDefault();

    const username = document.getElementById("username").value.trim();
    const password = document.getElementById("password").value.trim();
    const message = document.getElementById("loginMessage");

    // Demo credentials for this frontend-only dashboard.
    if (username === "admin" && password === "1234") {
      localStorage.setItem(LOGIN_KEY, "true");
      message.textContent = "";
      window.location.href = "./index.html";
      return;
    }

    message.textContent = "Invalid credentials. Please use admin / 1234.";
  });
}

function setupLogout() {
  const logoutButton = document.getElementById("logoutButton");
  if (!logoutButton) return;

  logoutButton.addEventListener("click", () => {
    localStorage.removeItem(LOGIN_KEY);
    window.location.href = "./login.html";
  });
}

function applySavedTheme() {
  const savedTheme = localStorage.getItem(THEME_KEY) || DEFAULT_THEME;
  document.body.classList.toggle("light-theme", savedTheme === "light");
}

function setupThemeButtons() {
  const toggles = [
    document.getElementById("themeToggle"),
    document.getElementById("settingsThemeToggle"),
  ].filter(Boolean);

  toggles.forEach((button) => {
    button.addEventListener("click", toggleTheme);
  });
}

function toggleTheme() {
  const isLight = document.body.classList.toggle("light-theme");
  localStorage.setItem(THEME_KEY, isLight ? "light" : "dark");
}

async function loadDashboardData() {
  const stocks = await fetchStockData();
  if (!stocks.length) return;

  // Calculate simple dashboard metrics from the local JSON dataset.
  const totalStocks = stocks.length;
  const marketValue = stocks.reduce((sum, stock) => sum + stock.price, 0);
  const totalGrowth = stocks.reduce((sum, stock) => sum + stock.change, 0);
  const averagePrice = marketValue / totalStocks;
  const bestStock = [...stocks].sort((a, b) => b.change - a.change)[0];

  setText("totalStocks", totalStocks);
  setText("marketValue", formatCurrency(marketValue));
  setText("growthValue", `${(totalGrowth / totalStocks).toFixed(2)}%`);
  setText("bestStock", `${bestStock.name} (${bestStock.change.toFixed(2)}%)`);
  setText("averagePrice", formatCurrency(averagePrice));
}

async function loadStockTable() {
  const stocks = await fetchStockData();
  const tableBody = document.getElementById("stockTableBody");
  if (!tableBody) return;

  if (!stocks.length) {
    tableBody.innerHTML = '<tr><td colspan="3">Unable to load stock data.</td></tr>';
    return;
  }

  tableBody.innerHTML = stocks
    .map((stock) => {
      const changeClass = stock.change >= 0 ? "positive-text" : "negative-text";
      const sign = stock.change >= 0 ? "+" : "";

      return `
        <tr>
          <td>${stock.name}</td>
          <td>${formatCurrency(stock.price)}</td>
          <td class="${changeClass}">${sign}${stock.change.toFixed(2)}%</td>
        </tr>
      `;
    })
    .join("");
}

async function loadAnalytics() {
  const stocks = await fetchStockData();
  if (!stocks.length) return;

  // Draw both charts with the same dataset so the page stays easy to maintain.
  drawBarChart("barChart", stocks);
  drawLineChart("lineChart", stocks);
}

async function fetchStockData() {
  try {
    // Fetch from the local JSON file so the UI updates dynamically.
    const response = await fetch("./data.json");
    return await response.json();
  } catch (error) {
    console.error("Unable to fetch stock data:", error);
    return [];
  }
}

function drawBarChart(canvasId, stocks) {
  const canvas = document.getElementById(canvasId);
  if (!canvas) return;

  const context = canvas.getContext("2d");
  const width = canvas.width;
  const height = canvas.height;
  const padding = 40;
  const chartHeight = height - padding * 2;
  const chartWidth = width - padding * 2;
  const maxPrice = Math.max(...stocks.map((stock) => stock.price));
  const colors = ["#8b5cf6", "#38bdf8", "#22c55e", "#fb923c", "#a78bfa", "#06b6d4"];

  context.clearRect(0, 0, width, height);
  drawChartFrame(context, width, height, padding);

  const barWidth = chartWidth / stocks.length - 18;

  stocks.forEach((stock, index) => {
    const x = padding + index * (barWidth + 18) + 10;
    const barHeight = (stock.price / maxPrice) * chartHeight;
    const y = height - padding - barHeight;

    context.fillStyle = colors[index % colors.length];
    context.fillRect(x, y, barWidth, barHeight);

    context.fillStyle = "#cbd5f5";
    context.font = "12px Segoe UI";
    context.fillText(stock.name, x, height - 16);
  });
}

function drawLineChart(canvasId, stocks) {
  const canvas = document.getElementById(canvasId);
  if (!canvas) return;

  const context = canvas.getContext("2d");
  const width = canvas.width;
  const height = canvas.height;
  const padding = 40;
  const values = stocks.map((stock) => stock.price + stock.change * 20);
  const maxValue = Math.max(...values);
  const minValue = Math.min(...values);
  const stepX = (width - padding * 2) / Math.max(values.length - 1, 1);
  const colors = ["#8b5cf6", "#38bdf8", "#22c55e", "#fb923c"];

  context.clearRect(0, 0, width, height);
  drawChartFrame(context, width, height, padding);

  context.beginPath();
  values.forEach((value, index) => {
    const x = padding + index * stepX;
    const y =
      height - padding - ((value - minValue) / Math.max(maxValue - minValue, 1)) * (height - padding * 2);

    if (index === 0) {
      context.moveTo(x, y);
    } else {
      context.lineTo(x, y);
    }
  });

  context.lineWidth = 3;
  context.strokeStyle = colors[0];
  context.stroke();

  values.forEach((value, index) => {
    const x = padding + index * stepX;
    const y =
      height - padding - ((value - minValue) / Math.max(maxValue - minValue, 1)) * (height - padding * 2);

    context.beginPath();
    context.fillStyle = colors[index % colors.length];
    context.arc(x, y, 6, 0, Math.PI * 2);
    context.fill();

    context.fillStyle = "#cbd5f5";
    context.font = "12px Segoe UI";
    context.fillText(stocks[index].name, x - 12, height - 16);
  });
}

function drawChartFrame(context, width, height, padding) {
  context.strokeStyle = "rgba(203, 213, 245, 0.18)";
  context.lineWidth = 1;

  for (let row = 0; row < 5; row += 1) {
    const y = padding + row * ((height - padding * 2) / 4);
    context.beginPath();
    context.moveTo(padding, y);
    context.lineTo(width - padding, y);
    context.stroke();
  }
}

function formatCurrency(value) {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(value);
}

function setText(id, value) {
  const element = document.getElementById(id);
  if (element) {
    element.textContent = String(value);
  }
}
