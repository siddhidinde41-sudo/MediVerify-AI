const imageInput = document.getElementById("imageInput");
const imagePreview = document.getElementById("imagePreview");
const extractButton = document.getElementById("extractButton");
const loadingState = document.getElementById("loadingState");
const verifyForm = document.getElementById("verifyForm");
let selectedFile = null;
let recognizedConfidence = 0;
let uploadedImagePath = "";
let intelligenceActive = false;
let assistantReviewSummary = "";

document.querySelectorAll(".tab").forEach((tab) => tab.addEventListener("click", () => {
  document.querySelectorAll(".tab").forEach((item) => item.classList.toggle("active", item === tab));
  document.getElementById("uploadTab").classList.toggle("hidden", tab.dataset.tab !== "upload");
  document.getElementById("cameraTab").classList.toggle("hidden", tab.dataset.tab !== "camera");
}));

function chooseImage(file) {
  if (!file) return;
  if (!file.type.startsWith("image/")) return window.showToast("Choose an image file.");
  if (file.size >= 10 * 1024 * 1024) return window.showToast("Image size must be under 10 MB.");
  selectedFile = file;
  imagePreview.src = URL.createObjectURL(file);
  imagePreview.classList.remove("hidden");
  extractButton.disabled = false;
  intelligenceActive = false;
  document.getElementById("medicineAssistant").classList.add("hidden");
  verifyForm.classList.add("hidden");
  document.getElementById("scanBarcodeButton").classList.remove("hidden");
  document.getElementById("verificationResult").classList.add("hidden");
}

imageInput.addEventListener("change", () => chooseImage(imageInput.files[0]));
const dropZone = document.getElementById("dropZone");
dropZone.addEventListener("click", (event) => {
  if (event.target !== imageInput) imageInput.click();
});
dropZone.addEventListener("dragover", (event) => { event.preventDefault(); dropZone.classList.add("dragover"); });
dropZone.addEventListener("dragleave", () => dropZone.classList.remove("dragover"));
dropZone.addEventListener("drop", (event) => {
  event.preventDefault();
  dropZone.classList.remove("dragover");
  chooseImage(event.dataTransfer.files[0]);
});

async function extractFromFile(file) {
  const form = new FormData();
  form.append("image", file);
  loadingState.classList.remove("hidden");
  try {
    const result = await apiRequest("/api/upload", { method: "POST", body: form });
    const values = result.fields;
    ["name", "batch_number", "manufacturer", "expiry_date"].forEach((field) => {
      verifyForm.elements[field].value = field === "name" ? values.medicine_name : values[field];
    });
    verifyForm.elements.mfg_date.value = values.mfg_date || "";
    recognizedConfidence = result.ocr_confidence;
    uploadedImagePath = result.image_path;
    verifyForm.elements.ocr_confidence.value = recognizedConfidence;
    verifyForm.elements.image_path.value = uploadedImagePath;
    document.getElementById("ocrConfidence").textContent = `OCR confidence ${recognizedConfidence}%`;
    const warning = document.getElementById("uploadWarning");
    warning.textContent = result.warning || "";
    warning.classList.toggle("hidden", !result.warning);
    await renderMedicineIntelligence(result.intelligence, values, recognizedConfidence);
    verifyForm.classList.remove("hidden");
  } catch (error) {
    window.showToast(error.message);
  } finally {
    loadingState.classList.add("hidden");
  }
}

async function renderMedicineIntelligence(analysis, originalFields, ocrConfidence) {
  if (!analysis) {
    analysis = await apiRequest("/api/medicine-intelligence", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ fields: originalFields, ocr_confidence: ocrConfidence }),
    });
  }
  intelligenceActive = true;
  document.getElementById("assistantReviewed").checked = false;
  document.getElementById("assistantConfirmationStatus").textContent = "Confirmation pending.";
  document.getElementById("medicineAssistant").classList.remove("hidden");
  const statusLabels = {
    reliable_suggestion: "Strong text match",
    uncertain: "Needs review",
    no_match: "No reliable match",
  };
  const status = analysis.match_status || "no_match";
  const statusElement = document.getElementById("assistantStatus");
  statusElement.textContent = statusLabels[status] || "Needs review";
  statusElement.className = `badge ${status === "reliable_suggestion" ? "success" : status === "uncertain" ? "warning" : "info"}`;

  const fieldLabels = {
    medicine_name: "Medicine name",
    batch_number: "Batch number",
    manufacturer: "Manufacturer",
    mfg_date: "Manufacturing date",
    expiry_date: "Expiry date",
  };
  const reviews = analysis.field_reviews || {};
  document.getElementById("assistantFields").innerHTML = Object.entries(fieldLabels).map(([field, label]) => {
    const review = reviews[field] || {};
    const original = review.original_value || "Not extracted";
    const suggestion = review.suggested_value || review.catalogue_reference || "";
    const state = review.status || "missing";
    const mappedField = field === "medicine_name" ? "name" : field;
    return `<article class="assistant-field">
      <div><strong>${escapeHtml(label)}</strong><span class="badge ${state === "missing" ? "warning" : state === "uncertain" ? "info" : "success"}">${escapeHtml(state)}</span></div>
      <p><span>OCR value:</span> ${escapeHtml(original)}</p>
      ${suggestion ? `<p><span>Catalogue suggestion/reference:</span> ${escapeHtml(suggestion)}</p>
        <button type="button" class="button secondary assistant-use" data-field="${mappedField}" data-value="${escapeHtml(suggestion)}">Use this value</button>` : ""}
      <small>${escapeHtml(review.explanation || "")}</small>
    </article>`;
  }).join("");

  const candidates = analysis.candidates || [];
  document.getElementById("assistantCandidates").innerHTML = candidates.length
    ? `<h3>Possible catalogue matches</h3>${candidates.map((candidate) => `
      <article class="assistant-candidate">
        <div><strong>${escapeHtml(candidate.medicine_name)}</strong><span>${escapeHtml(candidate.generic_name || "")}</span></div>
        <span class="match-score">Matching score ${Math.round(candidate.similarity_score * 100)}%</span>
        <p>${escapeHtml(candidate.match_explanation)}</p>
        <button type="button" class="button secondary assistant-use" data-field="name" data-value="${escapeHtml(candidate.medicine_name)}">Use suggested name</button>
      </article>`).join("")}`
    : "<p class='muted'>No catalogue candidates are available.</p>";

  document.querySelectorAll(".assistant-use").forEach((button) => {
    button.addEventListener("click", () => {
      verifyForm.elements[button.dataset.field].value = button.dataset.value;
      window.showToast("Suggestion copied for your review. Confirm it against the package.", "success");
    });
  });
  assistantReviewSummary =
    `${(analysis.missing_fields || []).length} missing field(s), ${(analysis.uncertain_fields || []).length} uncertain field(s).`;
  document.getElementById("assistantConfirmationStatus").textContent =
    `Review pending. ${assistantReviewSummary}`;
}

document.getElementById("assistantReviewed").addEventListener("change", (event) => {
  document.getElementById("assistantConfirmationStatus").textContent = event.target.checked
    ? `Review confirmed. ${assistantReviewSummary}`
    : `Review pending. ${assistantReviewSummary}`;
});

extractButton.addEventListener("click", () => selectedFile && extractFromFile(selectedFile));
document.getElementById("scanBarcodeButton").addEventListener("click", async () => {
  if (!selectedFile) return;
  const form = new FormData();
  form.append("image", selectedFile);
  try {
    const result = await apiRequest("/api/scan-barcode", { method: "POST", body: form });
    if (!result.barcodes.length) return window.showToast("No readable barcode found.", "error");
    verifyForm.elements.barcode_present.checked = true;
    const medicine = result.barcodes.find((item) => item.medicine)?.medicine;
    if (medicine) {
      verifyForm.elements.name.value = medicine.name;
      verifyForm.elements.batch_number.value = medicine.batch_number;
      verifyForm.elements.manufacturer.value = medicine.manufacturer;
      verifyForm.elements.expiry_date.value = medicine.expiry_date;
      verifyForm.classList.remove("hidden");
    }
    window.showToast(medicine ? "Barcode matched a registered medicine." : "Barcode read, but not found in the database.", medicine ? "success" : "error");
  } catch (error) { window.showToast(error.message); }
});

verifyForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (intelligenceActive && !document.getElementById("assistantReviewed").checked) {
    window.showToast("Review the Smart AI Medicine Assistant suggestions before verification.");
    document.getElementById("medicineAssistant").scrollIntoView({ behavior: "smooth", block: "nearest" });
    return;
  }
  const button = verifyForm.querySelector('button[type="submit"]');
  button.disabled = true;
  button.innerHTML = '<span class="spinner"></span> Verifying…';
  const body = Object.fromEntries(new FormData(verifyForm).entries());
  body.barcode_present = verifyForm.elements.barcode_present.checked;
  body.ocr_confidence = recognizedConfidence;
  try {
    const result = await apiRequest("/check", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    const card = document.getElementById("verificationResult");
    const symbols = { genuine: "✓", suspicious: "!", fake: "×", unknown: "?" };
    card.className = `result-card ${result.status}`;
    card.innerHTML = `<span class="result-symbol">${symbols[result.status] || "?"}</span>
      <div class="result-copy"><h2>${result.status} medicine</h2><p>${escapeHtml(result.message)}</p>
      <div class="result-meta">Verification confidence: ${result.confidence}% · AI prediction: ${result.ai_prediction.status} (${result.ai_prediction.confidence}%)</div></div>`;
    card.classList.remove("hidden");
    card.scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (error) { window.showToast(error.message); }
  finally { button.disabled = false; button.textContent = "Verify medicine"; }
});

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));
}
