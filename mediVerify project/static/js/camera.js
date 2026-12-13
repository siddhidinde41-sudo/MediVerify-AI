const cameraVideo = document.getElementById("cameraVideo");
const cameraCanvas = document.getElementById("cameraCanvas");
let cameraStream = null;

document.getElementById("startCamera").addEventListener("click", async () => {
  try {
    if (!navigator.mediaDevices?.getUserMedia) throw new Error("Camera access requires HTTPS or localhost.");
    cameraStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" }, audio: false });
    cameraVideo.srcObject = cameraStream;
    document.getElementById("cameraPlaceholder").classList.add("hidden");
    document.getElementById("captureButton").disabled = false;
  } catch (error) {
    window.showToast(`Could not start camera: ${error.message}`);
  }
});

document.getElementById("captureButton").addEventListener("click", () => {
  if (!cameraVideo.videoWidth) return window.showToast("Wait for the camera preview to appear.");
  cameraCanvas.width = cameraVideo.videoWidth;
  cameraCanvas.height = cameraVideo.videoHeight;
  cameraCanvas.getContext("2d").drawImage(cameraVideo, 0, 0);
  cameraCanvas.toBlob((blob) => {
    if (!blob) return window.showToast("Could not capture an image.");
    const file = new File([blob], "camera-capture.jpg", { type: "image/jpeg" });
    chooseImage(file);
    document.querySelector('[data-tab="upload"]').click();
    extractFromFile(file);
  }, "image/jpeg", 0.92);
});

window.addEventListener("pagehide", () => cameraStream?.getTracks().forEach((track) => track.stop()));
