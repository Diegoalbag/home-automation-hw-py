// Line charts for /graficas: one Chart.js chart per sensor from the JSON the page embeds.
// No request is made and no HTML is written; the only DOM change is what Chart.js draws.
(function () {
  "use strict";

  function tickLabel(ms) {
    return new Date(Number(ms)).toLocaleString("es", {
      day: "2-digit",
      month: "2-digit",
      hour: "2-digit",
      minute: "2-digit"
    });
  }

  function build(holder) {
    var data;
    try {
      data = JSON.parse(holder.textContent);
    } catch (err) {
      return;
    }
    var canvas = document.getElementById("chart-" + data.id);
    if (!canvas || typeof Chart === "undefined") {
      return;
    }
    var points = data.points.map(function (p) {
      return { x: p[0], y: p[1] };
    });
    var name = data.unit ? data.name + " (" + data.unit + ")" : data.name;
    new Chart(canvas, {
      type: "line",
      data: {
        datasets: [
          {
            label: name,
            data: points,
            borderColor: "#1b6ec2",
            backgroundColor: "#1b6ec2",
            borderWidth: 2,
            stepped: data.driver === "digital",
            pointRadius: points.length === 1 ? 4 : 0
          }
        ]
      },
      options: {
        parsing: false,
        animation: false,
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: {
            type: "linear",
            ticks: {
              maxTicksLimit: 6,
              callback: function (value) {
                return tickLabel(value);
              }
            }
          }
        },
        plugins: { legend: { display: false } }
      }
    });
  }

  document.querySelectorAll("script.series").forEach(build);
})();
