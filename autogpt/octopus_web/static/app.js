(() => {
  const meterSelect = document.getElementById("meter-select");
  const refreshBtn = document.getElementById("refresh-btn");
  const statusEl = document.getElementById("status");

  let intradayChart = null;
  let dailyChart = null;

  const setStatus = (msg, isError = false) => {
    statusEl.textContent = msg || "";
    statusEl.style.color = isError ? "var(--error)" : "var(--muted)";
  };

  const fmtTime = (iso) =>
    new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

  const fmtDay = (iso) =>
    new Date(iso).toLocaleDateString([], { month: "short", day: "numeric" });

  const renderChart = (canvasId, existing, labels, data, label, color) => {
    const ctx = document.getElementById(canvasId);
    if (existing) existing.destroy();
    return new Chart(ctx, {
      type: "bar",
      data: {
        labels,
        datasets: [
          {
            label,
            data,
            backgroundColor: color,
            borderColor: color,
            borderWidth: 1,
          },
        ],
      },
      options: {
        responsive: true,
        scales: {
          y: { beginAtZero: true, title: { display: true, text: "kWh" } },
          x: { ticks: { autoSkip: true, maxTicksLimit: 12 } },
        },
        plugins: { legend: { display: false } },
      },
    });
  };

  const loadConsumption = async () => {
    const selected = meterSelect.value;
    if (!selected) return;
    const [fuel, identifier, serial] = selected.split("|");
    setStatus("Loading…");

    const base = `/api/consumption?fuel=${encodeURIComponent(fuel)}&identifier=${encodeURIComponent(identifier)}&serial_number=${encodeURIComponent(serial)}`;

    try {
      const [intradayRes, dailyRes] = await Promise.all([
        fetch(`${base}&granularity=halfhour`).then((r) => r.json()),
        fetch(`${base}&granularity=day`).then((r) => r.json()),
      ]);

      if (intradayRes.error || dailyRes.error) {
        setStatus(intradayRes.error || dailyRes.error, true);
        return;
      }

      const fuelLabel = fuel === "gas" ? "Gas (kWh)" : "Electricity (kWh)";
      const color = fuel === "gas" ? "#3eb6ff" : "#ff7a1a";

      intradayChart = renderChart(
        "intraday-chart",
        intradayChart,
        intradayRes.points.map((p) => fmtTime(p.interval_start)),
        intradayRes.points.map((p) => p.consumption),
        fuelLabel,
        color
      );
      dailyChart = renderChart(
        "daily-chart",
        dailyChart,
        dailyRes.points.map((p) => fmtDay(p.interval_start)),
        dailyRes.points.map((p) => p.consumption),
        fuelLabel,
        color
      );

      const total = dailyRes.points.reduce((s, p) => s + (p.consumption || 0), 0);
      setStatus(`${dailyRes.points.length} days loaded · ${total.toFixed(1)} kWh total`);
    } catch (err) {
      setStatus(`Error: ${err.message}`, true);
    }
  };

  const loadMeters = async () => {
    setStatus("Loading meters…");
    try {
      const res = await fetch("/api/meters");
      const body = await res.json();
      if (body.error) {
        setStatus(body.error, true);
        return;
      }
      meterSelect.innerHTML = "";
      if (!body.meters.length) {
        setStatus("No meters found on this account.", true);
        return;
      }
      for (const m of body.meters) {
        const opt = document.createElement("option");
        opt.value = `${m.fuel}|${m.identifier}|${m.serial_number}`;
        opt.textContent = m.label;
        meterSelect.appendChild(opt);
      }
      setStatus("");
      await loadConsumption();
    } catch (err) {
      setStatus(`Error: ${err.message}`, true);
    }
  };

  meterSelect.addEventListener("change", loadConsumption);
  refreshBtn.addEventListener("click", loadConsumption);
  loadMeters();
})();
