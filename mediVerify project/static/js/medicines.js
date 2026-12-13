const medicineRows = document.getElementById("medicineRows");
const categoryFilter = document.getElementById("categoryFilter");
const medicineModal = document.getElementById("medicineModal");
const medicineForm = document.getElementById("medicineForm");
let medicineTimer;

async function loadMedicines() {
  const params = new URLSearchParams();
  if (document.getElementById("medicineSearch").value.trim()) params.set("search", document.getElementById("medicineSearch").value.trim());
  if (categoryFilter.value) params.set("category", categoryFilter.value);
  try {
    const data = await apiRequest(`/api/medicines?${params}`);
    const previous = categoryFilter.value;
    categoryFilter.innerHTML = '<option value="">All categories</option>' + data.categories.map((name) => `<option>${escapeHtml(name)}</option>`).join("");
    categoryFilter.value = previous;
    if (window.canManageMedicines) {
      const selected = medicineForm.elements.category.value;
      medicineForm.elements.category.innerHTML = data.categories.map((name) => `<option>${escapeHtml(name)}</option>`).join("");
      medicineForm.elements.category.value = selected;
    }
    medicineRows.innerHTML = data.medicines.map((item) =>
      `<tr><td class="medicine-cell">${escapeHtml(item.name)}</td><td>${escapeHtml(item.generic_name)}</td><td>${escapeHtml(item.batch_number)}</td>
      <td>${escapeHtml(item.manufacturer)}</td><td>${escapeHtml(item.category)}</td><td>${escapeHtml(item.expiry_date)}</td>
      ${window.canManageMedicines ? `<td><button class="text-link edit-medicine" data-id="${item.id}">Edit</button> · <button class="text-link delete-medicine" data-id="${item.id}">Delete</button></td>` : ""}</tr>`
    ).join("") || `<tr><td colspan="${window.canManageMedicines ? 7 : 6}" class="empty-state">No medicines found.</td></tr>`;
    if (window.canManageMedicines) bindRowActions(data.medicines);
  } catch (error) {
    window.showToast(error.message);
    medicineRows.innerHTML = '<tr><td colspan="7" class="empty-state">Unable to load medicines.</td></tr>';
  }
}

function bindRowActions(medicines) {
  document.querySelectorAll(".edit-medicine").forEach((button) => button.addEventListener("click", () => {
    const medicine = medicines.find((item) => item.id === Number(button.dataset.id));
    medicineForm.reset();
    Object.entries(medicine).forEach(([key, value]) => {
      if (medicineForm.elements[key]) medicineForm.elements[key].value = value;
    });
    document.getElementById("modalTitle").textContent = "Edit medicine";
    medicineModal.classList.remove("hidden");
  }));
  document.querySelectorAll(".delete-medicine").forEach((button) => button.addEventListener("click", async () => {
    if (!window.confirm("Delete this medicine from the database?")) return;
    try { await apiRequest(`/api/medicines/${button.dataset.id}`, { method: "DELETE" }); loadMedicines(); }
    catch (error) { window.showToast(error.message); }
  }));
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));
}

document.getElementById("medicineSearch").addEventListener("input", () => {
  clearTimeout(medicineTimer);
  medicineTimer = setTimeout(loadMedicines, 250);
});
categoryFilter.addEventListener("change", loadMedicines);

if (window.canManageMedicines) {
  const close = () => medicineModal.classList.add("hidden");
  document.getElementById("addMedicine").addEventListener("click", () => {
    medicineForm.reset();
    medicineForm.elements.id.value = "";
    document.getElementById("modalTitle").textContent = "Add medicine";
    medicineModal.classList.remove("hidden");
  });
  document.getElementById("closeModal").addEventListener("click", close);
  document.getElementById("cancelModal").addEventListener("click", close);
  medicineForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const body = Object.fromEntries(new FormData(medicineForm).entries());
    const id = body.id;
    delete body.id;
    try {
      await apiRequest(id ? `/api/medicines/${id}` : "/api/medicines", {
        method: id ? "PUT" : "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
      });
      close();
      loadMedicines();
      window.showToast("Medicine saved.", "success");
    } catch (error) { window.showToast(error.message); }
  });
}
loadMedicines();
