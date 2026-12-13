function formatTime(value) {
  const parsed = new Date(value.replace(" ", "T") + (value.endsWith("Z") ? "" : "Z"));
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
}

function badge(result) {
  const safeResult = ["genuine", "fake", "suspicious", "unknown"].includes(result) ? result : "unknown";
  return `<span class="badge ${safeResult}">${safeResult}</span>`;
}

async function loadDashboard() {
  const button = document.getElementById("refreshDashboard");
  button.disabled = true;
  try {
    const data = await apiRequest("/api/dashboard");
    document.getElementById("totalMedicines").textContent = data.total_medicines;
    document.getElementById("totalVerifications").textContent = data.total_verifications;
    document.getElementById("verificationsToday").textContent = data.verifications_today;
    document.getElementById("thisWeek").textContent = data.this_week;
    const resultLabels = { danger: "Fake", success: "Genuine", warning: "Suspicious" };
    const colors = { danger: "danger", success: "success", warning: "warning" };
    const maxResult = Math.max(1, ...Object.values(data.results));
    document.getElementById("resultBars").innerHTML = Object.keys(resultLabels).map((key) =>
      `<div><div class="bar-title"><span>${resultLabels[key]}</span><span>${data.results[key] || 0}</span></div>
       <div class="bar-track"><div class="bar-fill fill-${colors[key]}" style="width:${((data.results[key] || 0) / maxResult) * 100}%"></div></div></div>`
    ).join("");
    const maxCategory = Math.max(1, ...data.categories.map((item) => item.count));
    document.getElementById("categoryBars").innerHTML = data.categories.map((item) =>
      `<div class="category-line"><span>${item.name}</span><div class="category-track"><div class="category-fill" style="width:${(item.count / maxCategory) * 100}%"></div></div><span>${item.count}</span></div>`
    ).join("");
    const rows = data.recent.map((item) =>
      `<tr><td class="medicine-cell">${escapeHtml(item.medicine_name)}</td><td>${escapeHtml(item.batch_number || "—")}</td>
       <td>${escapeHtml(item.manufacturer || "—")}</td><td>${badge(item.result)}</td><td>${formatTime(item.created_at)}</td></tr>`
    );
    document.getElementById("recentRows").innerHTML = rows.join("") || '<tr><td colspan="5" class="empty-state">No verifications yet.</td></tr>';
  } catch (error) {
    window.showToast(error.message);
  } finally {
    button.disabled = false;
  }
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));
}

document.getElementById("refreshDashboard").addEventListener("click", loadDashboard);
loadDashboard();
