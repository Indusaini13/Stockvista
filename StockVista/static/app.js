document.addEventListener("DOMContentLoaded", () => {
  applySavedTheme();
  setupThemeButtons();
  setupLiveAnalyzer();

  if (window.stockVistaAnalytics && document.getElementById("comparisonChart")) {
    renderAnalyticsCharts(window.stockVistaAnalytics);
  }

  if (window.stockVistaPortfolio && document.getElementById("portfolioChart")) {
    renderPortfolioChart(window.stockVistaPortfolio);
  }
});

let liveAnalysisChart;

function applySavedTheme() {
  const savedTheme = localStorage.getItem("stockvista_theme") || "dark";
  document.body.classList.toggle("light-theme", savedTheme === "light");
}

function setupThemeButtons() {
  [document.getElementById("themeToggle"), document.getElementById("settingsThemeToggle")]
    .filter(Boolean)
    .forEach((button) => {
      button.addEventListener("click", () => {
        const isLight = document.body.classList.toggle("light-theme");
        localStorage.setItem("stockvista_theme", isLight ? "light" : "dark");
      });
    });
}

function createStableChartOptions() {
  return {
    responsive: false,
    animation: false,
    maintainAspectRatio: true,
    resizeDelay: 300,
    plugins: {
      legend: {
        labels: {
          color: "#cbd5f5"
        }
      }
    },
    scales: {
      x: {
        ticks: { color: "#cbd5f5" },
        grid: { color: "rgba(203, 213, 245, 0.12)" }
      },
      y: {
        ticks: { color: "#cbd5f5" },
        grid: { color: "rgba(203, 213, 245, 0.12)" }
      }
    }
  };
}

function renderAnalyticsCharts(analytics) {
  new Chart(document.getElementById("comparisonChart"), {
    type: "bar",
    data: {
      labels: analytics.comparison_labels,
      datasets: [{ label: "Stock Price", data: analytics.comparison_prices, backgroundColor: "#8b5cf6" }],
    },
    options: createStableChartOptions(),
  });

  new Chart(document.getElementById("timeSeriesChart"), {
    type: "line",
    data: {
      labels: analytics.time_series_labels,
      datasets: [{ label: "Time Series", data: analytics.time_series_values, borderColor: "#22c55e", tension: 0.25 }],
    },
    options: createStableChartOptions(),
  });
}

function renderPortfolioChart(portfolio) {
  new Chart(document.getElementById("portfolioChart"), {
    type: "pie",
    data: {
      labels: portfolio.pie_labels,
      datasets: [{ data: portfolio.pie_values, backgroundColor: ["#8b5cf6", "#3b82f6", "#22c55e", "#f97316"] }],
    },
    options: {
      responsive: false,
      animation: false,
      maintainAspectRatio: true,
      plugins: {
        legend: {
          labels: {
            color: "#cbd5f5"
          }
        }
      }
    },
  });
}

function setupLiveAnalyzer() {
  const selectors = Array.from(document.querySelectorAll(".stock-selector"));
  const analyzeButton = document.getElementById("analyzeSelectionButton");
  if (!selectors.length) {
    return;
  }

  selectors.forEach((input) => {
    input.addEventListener("change", handleSelectionChange);
  });

  if (analyzeButton) {
    analyzeButton.addEventListener("click", updateLiveAnalyzer);
  }

  handleSelectionChange();
  renderLiveAnalyzer(window.stockVistaInitialAnalysis || emptyAnalysisState());
}

function handleSelectionChange() {
  const selectedSymbols = Array.from(document.querySelectorAll(".stock-selector:checked")).map(
    (input) => input.value
  );

  updateSelectionCounter(selectedSymbols.length);
}

async function updateLiveAnalyzer() {
  const selectedSymbols = Array.from(document.querySelectorAll(".stock-selector:checked")).map(
    (input) => input.value
  );

  if (!selectedSymbols.length) {
    renderLiveAnalyzer(emptyAnalysisState());
    renderAnalyzerError("Select at least one stock, then click Analyze Selected Records.");
    return;
  }

  try {
    const response = await fetch("/api/live-analyzer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ symbols: selectedSymbols }),
    });

    if (!response.ok) {
      throw new Error("Live analysis request failed.");
    }

    const analysis = await response.json();
    renderLiveAnalyzer(analysis);
  } catch (error) {
    renderAnalyzerError(error.message);
  }
}

function updateSelectionCounter(count) {
  const counter = document.getElementById("selectionCounter");
  if (counter) {
    counter.textContent = `${count} selected`;
  }
}

function renderLiveAnalyzer(analysis) {
  setText("selectedCount", analysis.selected_count);
  setText("investmentValue", formatMoney(analysis.investment));
  setText("revenueValue", formatMoney(analysis.total_revenue));
  renderLiveAnalysisChart(analysis);

  const profitLossElement = document.getElementById("profitLossValue");
  if (profitLossElement) {
    profitLossElement.textContent = analysis.selected_count
      ? `${analysis.profit_loss_label}: ${formatMoney(analysis.profit_loss)}`
      : "0.00";
    profitLossElement.classList.toggle("positive-text", analysis.selected_count > 0 && analysis.profit_loss >= 0);
    profitLossElement.classList.toggle("negative-text", analysis.selected_count > 0 && analysis.profit_loss < 0);
  }

  setText(
    "topPickValue",
    analysis.top_pick
      ? `${analysis.top_pick.name} (${analysis.top_pick.growth_percent}%)`
      : "Select records to begin"
  );
  setText("averageGrowthValue", `${Number(analysis.average_growth).toFixed(2)}%`);

  const tableBody = document.getElementById("analysisResultsBody");
  if (!tableBody) {
    return;
  }

  if (!analysis.records.length) {
    tableBody.innerHTML = '<tr><td colspan="3">Choose stocks from the table to see the live analysis.</td></tr>';
    return;
  }

  tableBody.innerHTML = analysis.records
    .map(
      (record) => `
        <tr>
          <td>
            <strong>${escapeHtml(record.name)}</strong>
            <div class="table-subtext">${escapeHtml(record.symbol)}</div>
          </td>
          <td>${formatMoney(record.price)}</td>
          <td class="${record.profit_loss >= 0 ? "positive-text" : "negative-text"}">${formatMoney(record.profit_loss)}</td>
        </tr>
      `
    )
    .join("");
}

function renderAnalyzerError(message) {
  const tableBody = document.getElementById("analysisResultsBody");
  if (tableBody) {
    tableBody.innerHTML = `<tr><td colspan="3">${escapeHtml(message)}</td></tr>`;
  }
}

function setText(id, value) {
  const element = document.getElementById(id);
  if (element) {
    element.textContent = value;
  }
}

function emptyAnalysisState() {
  return {
    selected_count: 0,
    investment: 0,
    total_revenue: 0,
    profit_loss: 0,
    average_growth: 0,
    top_pick: null,
    records: [],
  };
}

function renderLiveAnalysisChart(analysis) {
  const canvas = document.getElementById("liveAnalysisChart");
  if (!canvas || typeof Chart === "undefined") {
    return;
  }

  if (liveAnalysisChart) {
    liveAnalysisChart.destroy();
  }

  const labels = analysis.records.map((record) => record.name);
  const currentPrices = analysis.records.map((record) => Number(record.price));
  const previousClose = analysis.records.map((record) => Number(record.previous_close));

  liveAnalysisChart = new Chart(canvas, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: "Current Price",
          data: currentPrices,
          backgroundColor: "#8b5cf6",
          borderRadius: 10,
        },
        {
          label: "Previous Close",
          data: previousClose,
          backgroundColor: "#38bdf8",
          borderRadius: 10,
        },
      ],
    },
    options: {
      ...createStableChartOptions(),
      plugins: {
        ...createStableChartOptions().plugins,
        legend: {
          labels: {
            color: "#cbd5f5"
          }
        },
        tooltip: {
          enabled: true
        }
      },
      scales: {
        ...createStableChartOptions().scales,
        y: {
          ...createStableChartOptions().scales.y,
          beginAtZero: true
        }
      }
    },
  });
}

function formatMoney(value) {
  return Number(value || 0).toFixed(2);
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}
