const video = document.getElementById('video');
const canvas = document.getElementById('canvas');
const status = document.getElementById('status');
let stream;

async function startCamera() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    status.textContent = 'Your browser does not support camera access.';
    return;
  }
  try {
    stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
    video.srcObject = stream;
    status.textContent = 'Camera started. Recognition will run when frames are captured.';
    setInterval(captureFrame, 2000);
  } catch (error) {
    status.textContent = 'Camera access denied or unavailable.';
  }
}

function captureFrame() {
  if (!video.videoWidth) return;
  const context = canvas.getContext('2d');
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  context.drawImage(video, 0, 0, canvas.width, canvas.height);
  const imageData = canvas.toDataURL('image/jpeg', 0.8);
  fetch('/api/recognize', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ image: imageData })
  })
    .then(async (response) => {
      const text = await response.text();
      let data;
      try {
        data = JSON.parse(text);
      } catch (error) {
        status.textContent = `Recognition failed: ${text || 'invalid server response'}`;
        return;
      }
      if (data.success && data.recognized.length) {
        status.textContent = `Recognized: ${data.recognized.map((item) => `${item.name} (${item.roll_no})`).join(', ')}`;
      } else if (data.message) {
        status.textContent = data.message;
      } else {
        status.textContent = 'No face recognized yet.';
      }
    })
    .catch((error) => {
      console.error('Recognition fetch error:', error);
      status.textContent = 'Recognition request failed.';
    });
}

