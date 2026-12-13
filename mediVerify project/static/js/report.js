document.getElementById("reportForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button[type="submit"]');
  button.disabled = true;
  button.textContent = "Submitting…";
  try {
    const data = await apiRequest("/api/report-fake", { method: "POST", body: new FormData(form) });
    const message = document.getElementById("reportSuccess");
    message.textContent = data.message;
    message.classList.remove("hidden");
    form.reset();
  } catch (error) {
    window.showToast(error.message);
  } finally {
    button.disabled = false;
    button.textContent = "Submit report";
  }
});
