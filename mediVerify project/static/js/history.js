const historyBody = document.getElementById("historyRows");
let searchTimer;

async function loadHistory() {
  const params = new URLSearchParams();
  if (document.getElementById("historySearch").value.trim()) params.set("search", document.getElementById("historySearch").value.trim());
  if (document.getElementById("resultFilter").value) params.set("result", document.getElementById("resultFilter").value);
  try {
    const data = await apiRequest(`/api/history?${params}`);
    historyBody.innerHTML = data.verifications.map((item) =>
      `<tr><td class="medicine-cell">${escapeHtml(item.medicine_name)}</td><td>${escapeHtml(item.batch_number || "—")}</td>
      <td>${escapeHtml(item.manufacturer || "—")}</td><td><span class="badge ${item.result}">${item.result}</span></td>
      <td>${Number(item.confidence).toFixed(1)}%</td><td>${escapeHtml(item.created_at)}</td></tr>`
    ).join("") || '<tr><td colspan="6" class="empty-state">No matching verifications.</td></tr>';
  } catch (error) {
    window.showToast(error.message);
    historyBody.innerHTML = '<tr><td colspan="6" class="empty-state">Unable to load history.</td></tr>';
  }
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));
}

document.getElementById("historySearch").addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadHistory, 250);
});
document.getElementById("resultFilter").addEventListener("change", loadHistory);
loadHistory();
