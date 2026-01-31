function loadSensorStatus() {
  fetch("/sensor-status")
    .then(res => res.json())
    .then(data => {
      document.getElementById("temp").innerText  = data.temperature;
      document.getElementById("hum").innerText   = data.humidity;
      document.getElementById("soil").innerText  = data.soil;
      document.getElementById("light").innerText = data.light;
    })
    .catch(err => {
      console.error("Sensor fetch error:", err);
    });
}

// Load once immediately
loadSensorStatus();

// Refresh every 5 seconds
setInterval(loadSensorStatus, 5000);
