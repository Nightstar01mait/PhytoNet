fetch("/sensor-history")
  .then(res => {
    if (!res.ok) throw new Error("API not found");
    return res.json();
  })
  .then(data => {
    const ctx = document.getElementById("soilChart").getContext("2d");

    new Chart(ctx, {
      type: "line",
      data: {
        labels: data.labels,
        datasets: [{
          label: "Soil Moisture",
          data: data.soil,
          borderColor: "green",
          fill: false
        }]
      }
    });
  })
  .catch(err => console.error("Chart Fetch Error:", err));
