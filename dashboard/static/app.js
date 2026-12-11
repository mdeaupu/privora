const loginView = document.getElementById("login-view");
const dashboardView = document.getElementById("dashboard-view");
const loginForm = document.getElementById("login-form");
const loginError = document.getElementById("login-error");
const statusBanner = document.getElementById("status-banner");
const refreshBtn = document.getElementById("refresh-btn");
const logoutBtn = document.getElementById("logout-btn");

let quotaChartInstance = null;

function formatBytes(bytes) {
  if (bytes === null || bytes === undefined) return "Unlimited";
  if (bytes === 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const idx = Math.min(
    Math.floor(Math.log(bytes) / Math.log(1024)),
    units.length - 1,
  );
  const value = bytes / Math.pow(1024, idx);
  return `${value.toFixed(idx === 0 ? 0 : 2)} ${units[idx]}`;
}

function showView(viewName) {
  if (viewName === "login") {
    loginView.classList.remove("hidden");
    dashboardView.classList.add("hidden");
  } else {
    loginView.classList.add("hidden");
    dashboardView.classList.remove("hidden");
  }
}

function showBanner(message, type = "warning") {
  if (!message) {
    statusBanner.classList.add("hidden");
    return;
  }
  statusBanner.textContent = message;
  statusBanner.className = `alert alert-${type}`;
}

function renderChart(users) {
  const ctx = document.getElementById("quotaChart").getContext("2d");
  const labels = users.map((u) => u.user_id);
  const usedMB = users.map((u) =>
    Number((u.used_bytes / (1024 * 1024)).toFixed(2)),
  );
  const quotaMB = users.map((u) =>
    u.is_unlimited || u.quota_bytes === null
      ? 0
      : Number((u.quota_bytes / (1024 * 1024)).toFixed(2)),
  );

  document.getElementById("chart-summary-text").textContent =
    `Menampilkan ${users.length} akun (satuan MB)`;

  if (quotaChartInstance) {
    quotaChartInstance.destroy();
  }

  quotaChartInstance = new Chart(ctx, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: "Terpakai (MB)",
          data: usedMB,
          backgroundColor: "#8B3DFF",
          borderRadius: 6,
        },
        {
          label: "Kuota Terbatas (MB)",
          data: quotaMB,
          backgroundColor: "#37345F",
          borderRadius: 6,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          labels: { color: "#C2C0D8" },
        },
      },
      scales: {
        x: {
          ticks: { color: "#C2C0D8" },
          grid: { color: "rgba(55, 52, 95, 0.35)" },
        },
        y: {
          beginAtZero: true,
          ticks: { color: "#C2C0D8" },
          grid: { color: "rgba(55, 52, 95, 0.35)" },
        },
      },
    },
  });
}

function renderTable(users) {
  const tbody = document.getElementById("users-tbody");
  tbody.innerHTML = "";

  if (!users.length) {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td colspan="7" class="empty-cell">Belum ada data pengguna dari Nextcloud.</td>`;
    tbody.appendChild(tr);
    return;
  }

  users.forEach((user) => {
    const tr = document.createElement("tr");

    let statusBadge = `<span class="badge badge-success">Normal</span>`;
    if (user.is_unlimited) {
      statusBadge = `<span class="badge badge-neutral">Unlimited</span>`;
    } else if (user.is_over_quota) {
      statusBadge = `<span class="badge badge-danger">Melebihi Kuota</span>`;
    } else if (user.usage_percentage >= 85) {
      statusBadge = `<span class="badge badge-warning">Hampir Penuh</span>`;
    }

    const percentDisplay = user.is_unlimited
      ? "Unlimited"
      : `${user.usage_percentage.toFixed(1)}%`;

    tr.innerHTML = `
      <td><strong>${user.user_id}</strong></td>
      <td>${user.is_unlimited ? "Unlimited" : "Terbatas"}</td>
      <td class="tabular">${formatBytes(user.quota_bytes)}</td>
      <td class="tabular">${formatBytes(user.used_bytes)}</td>
      <td class="tabular">${formatBytes(user.free_bytes)}</td>
      <td class="tabular">${percentDisplay}</td>
      <td>${statusBadge}</td>
    `;
    tbody.appendChild(tr);
  });
}

async function loadDashboard() {
  refreshBtn.disabled = true;
  refreshBtn.textContent = "Memuat...";
  showBanner(null);

  try {
    const res = await fetch("/api/dashboard/summary");
    if (res.status === 401) {
      showView("login");
      return;
    }

    const data = await res.json();
    if (!res.ok) {
      showView("dashboard");
      showBanner(data.detail || "Gagal memuat data dari Nextcloud.", "danger");
      return;
    }

    showView("dashboard");

    const updatedDate = new Date(data.generated_at);
    document.getElementById("last-updated").textContent =
      `Diperbarui: ${updatedDate.toLocaleString("id-ID")}`;

    document.getElementById("kpi-users").textContent = data.summary.total_users;
    document.getElementById("kpi-allocated").textContent = formatBytes(
      data.summary.total_allocated_bytes,
    );
    document.getElementById("kpi-used").textContent = formatBytes(
      data.summary.total_used_bytes,
    );
    document.getElementById("kpi-percent").textContent =
      `${data.summary.overall_usage_percentage.toFixed(1)}%`;

    if (data.partial_failure && data.warning_message) {
      showBanner(data.warning_message, "warning");
    }

    renderChart(data.users);
    renderTable(data.users);
  } catch {
    showView("dashboard");
    showBanner(
      "Terjadi gangguan jaringan saat menghubungi server dashboard.",
      "danger",
    );
  } finally {
    refreshBtn.disabled = false;
    refreshBtn.textContent = "Refresh Data";
  }
}

loginForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  loginError.classList.add("hidden");

  const username = document.getElementById("username").value.trim();
  const password = document.getElementById("password").value;

  try {
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });

    if (!res.ok) {
      const err = await res.json();
      loginError.textContent = err.detail || "Login gagal.";
      loginError.classList.remove("hidden");
      return;
    }

    loginForm.reset();
    await loadDashboard();
  } catch {
    loginError.textContent = "Server tidak dapat dijangkau.";
    loginError.classList.remove("hidden");
  }
});

refreshBtn.addEventListener("click", loadDashboard);

logoutBtn.addEventListener("click", async () => {
  await fetch("/api/auth/logout", {
    method: "POST",
    headers: { "X-Requested-With": "XMLHttpRequest" },
  });
  showView("login");
});

// Inisialisasi saat halaman dibuka
loadDashboard();
