console.log("JS FILE LOADED");
console.log("Chart JS Loaded");

// -------- LIVE DATA --------
fetch("/live-data")
  .then(res => res.json())
  .then(data => {
    if (document.getElementById("temp"))
      document.getElementById("temp").innerText = data.temperature;

    if (document.getElementById("hum"))
      document.getElementById("hum").innerText = data.humidity;

    if (document.getElementById("soil"))
      document.getElementById("soil").innerText = data.soil;

    if (document.getElementById("light"))
      document.getElementById("light").innerText = data.light;
  })
  .catch(err => console.error("Live data error:", err));

// -------- ML PREDICTION (SENSOR BASED) --------
function predictHealth() {
  fetch("/live-data")
    .then(res => res.json())
    .then(sensor => {
      return fetch("/predict", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(sensor)
      });
    })
    .then(res => res.json())
    .then(result => {
      document.getElementById("mlResult").innerText =
        `Plant Health: ${result.status} (${result.confidence}%)`;
    })
    .catch(err => console.error("ML Health Error:", err));

  // Sensor fault check
  fetch("/sensor-fault")
    .then(res => res.json())
    .then(data => {
      if (data.fault) {
        alert("⚠ Sensor Fault Detected:\n" + data.details.join(", "));
      }
    });
}

// -------- UI UPDATE HELPERS --------
function update(id, obj) {
  document.getElementById(id + "Val").innerText = obj.value;
  document.getElementById(id + "Led").className =
    "led " + (obj.active ? "on" : "off");
}

// -------- NPK DATA --------
function fetchNPK() {
  fetch("/nutrient-status")
    .then(res => res.json())
    .then(data => {
      document.getElementById("nitrogen").innerText = data.nitrogen || "--";
      document.getElementById("phosphorus").innerText = data.phosphorus || "--";
      document.getElementById("potassium").innerText = data.potassium || "--";
    })
    .catch(err => console.error("NPK fetch error:", err));
}

// -------- ML PREDICTION (MANUAL INPUT) --------
function predict() {
  const data = {
    sensor1: Number(document.getElementById("sensor1").value),
    sensor2: Number(document.getElementById("sensor2").value),
    sensor3: Number(document.getElementById("sensor3").value)
  };

  fetch("/predict", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data)
  })
    .then(res => res.json())
    .then(result => {
      document.getElementById("label").innerText = result.prediction;
      document.getElementById("confidence").innerText =
        (result.confidence * 100).toFixed(2) + "%";
      document.getElementById("time").innerText =
        result.inference_time_ms + " ms";
    })
    .catch(() => alert("ML Server not reachable"));
}

function savePlant() {
  const interval = document.getElementById("interval").value;

  if (!interval) {
    alert("Please enter interval");
    return;
  }

  fetch("/add-plant", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      interval: interval
    })
  })
  .then(res => res.json())
  .then(data => {
    alert(
      "Plant added!\nPlant ID: " +
      data.plant_id +
      "\nInterval: " +
      data.interval +
      " minutes"
    );
  });
}

// -------- AUTO REFRESH --------
setInterval(fetchNPK, 5000);
fetchNPK();
