const { width, height } = document.currentScript.dataset;
const fields = new Map(Array.from(document.querySelectorAll("[data-field]"), el => [el.dataset.field, el]));
const meters = new Map(Array.from(document.querySelectorAll("[data-meter]"), el => [el.dataset.meter, el]));
const refreshMs = 20_000;
const statusLine = document.querySelector(".topbar .right");
const footer = document.querySelector(".botbar .right");
const chart = document.getElementById("cpu-history");
const marker = document.getElementById("cpu-current");
const cpuHistory = [];
const networkHistory = [];
const networkScale = document.getElementById("network-scale");
const networkSeries = ["rx", "tx"].map(direction => ({
  direction,
  line: document.getElementById(`${direction}-history`),
  marker: document.getElementById(`${direction}-current`),
}));
let lastSample;
let timer;
let refreshing = false;

function fit() {
  const scale = Math.min(window.innerWidth / Number(width), window.innerHeight / Number(height));
  document.documentElement.style.setProperty("--wallpaper-scale", scale);
}

function addOpacityControl() {
  const input = document.getElementById("text-opacity");
  const output = document.getElementById("text-opacity-value");
  const storageKey = "live-wallpaper.text-opacity";
  const defaultValue = input.value;
  try {
    input.value = localStorage.getItem(storageKey) ?? defaultValue;
  } catch {
    // A wallpaper host may disable storage.
  }

  function updateOpacity() {
    const min = Number(input.min);
    const max = Number(input.max);
    // The panel already supplies the minimum tint. Composite the remaining opacity above it.
    const overlay = (input.valueAsNumber - min) / (max - min);
    document.documentElement.style.setProperty("--text-opacity-overlay", overlay);
    input.style.setProperty("--opacity-fill", `${overlay * 100}%`);
    output.value = `${input.value}%`;
    input.setAttribute("aria-valuetext", output.value);
  }

  input.addEventListener("input", updateOpacity);
  input.addEventListener("change", () => {
    try {
      localStorage.setItem(storageKey, input.value);
    } catch {
      // The new opacity still applies for this session.
    }
  });
  updateOpacity();
}

function value(field, text) {
  const target = fields.get(field);
  if (target && target.textContent !== text) target.textContent = text;
}

function meter(field, percent, label = percent == null ? "—" : `${percent}%`) {
  value(field, label);
  const bar = meters.get(field);
  const size = `${Math.max(0, Math.min(100, percent ?? 0))}%`;
  if (bar && bar.style.width !== size) bar.style.width = size;
}

function sizeLabel(bytes) {
  return `${(bytes / 1024 ** 3).toFixed(1)} GiB`;
}

function rateLabel(rate) {
  const units = ["B/s", "KiB/s", "MiB/s", "GiB/s"];
  let unit = 0;
  while (rate >= 1024 && unit < units.length - 1) {
    rate /= 1024;
    unit++;
  }
  return `${unit === 0 ? Math.round(rate) : rate.toFixed(1)} ${units[unit]}`;
}

function uptimeLabel(seconds) {
  const minutes = Math.floor(seconds / 60);
  return `${Math.floor(minutes / 1440)}d ${Math.floor(minutes / 60) % 24}h ${minutes % 60}m`;
}

function updateChart(cpu) {
  cpuHistory.push(cpu);
  if (cpuHistory.length > 24) cpuHistory.shift();
  const points = cpuHistory.map((value, index) => {
    const x = 517 - (cpuHistory.length - 1 - index) * 514 / 23;
    const y = 53 - value / 100 * 50;
    return [x, y];
  });
  chart.setAttribute("points", points.map(point => point.join(",")).join(" "));
  const [x, y] = points[points.length - 1];
  marker.setAttribute("cx", x);
  marker.setAttribute("cy", y);
  marker.setAttribute("visibility", "visible");
}

function updateNetwork(network, sampledAt) {
  value("rx", network ? rateLabel(network.rx) : "—");
  value("tx", network ? rateLabel(network.tx) : "—");
  if (sampledAt === lastSample) return;

  if (lastSample != null && sampledAt - lastSample > refreshMs * 2) networkHistory.length = 0;
  if (network) networkHistory.push(network);
  if (networkHistory.length > 24) networkHistory.shift();

  const maxRate = Math.max(1024, ...networkHistory.map(({ rx, tx }) => Math.max(rx, tx)));
  const ceiling = 2 ** Math.ceil(Math.log2(maxRate));
  networkScale.textContent = networkHistory.length ? rateLabel(ceiling) : "";
  for (const { direction, line, marker } of networkSeries) {
    const points = networkHistory.map((sample, index) => {
      const x = 517 - (networkHistory.length - 1 - index) * 514 / 23;
      const y = 70 - sample[direction] / ceiling * 50;
      return [x, y];
    });
    line.setAttribute("points", points.map(point => point.join(",")).join(" "));
    const endpoint = points[points.length - 1];
    marker.setAttribute("visibility", endpoint ? "visible" : "hidden");
    if (endpoint) {
      marker.setAttribute("cx", endpoint[0]);
      marker.setAttribute("cy", endpoint[1]);
    }
  }
}

function updateProcesses(processes) {
  for (let index = 0; fields.has(`processName${index}`); index++) {
    const process = processes?.[index];
    value(`processName${index}`, process?.name ?? "—");
    value(`processPid${index}`, process ? String(process.pid) : "—");
    value(`processCpu${index}`, process ? `${process.cpu.toFixed(1)}%` : "—");
  }
}

function render(data) {
  value("os", data.os);
  value("arch", data.arch);
  value("cpuModel", data.cpuModel);
  value("coreCount", String(data.coreCount));
  value("uptime", uptimeLabel(data.uptime));
  meter("cpu", data.cpu);
  data.cores.forEach((percent, index) => meter(`core${index}`, percent));
  const { available, free, total } = data.memory;
  if (available != null && total > 0) {
    meter("memory", available / total * 100, sizeLabel(available));
  } else {
    meter("memory", null);
  }
  value("memoryDetails", `${sizeLabel(free)} / ${sizeLabel(total)}`);
  if (data.disk && data.disk.total > 0) {
    meter("disk", data.disk.free / data.disk.total * 100, sizeLabel(data.disk.free));
    value("diskSize", sizeLabel(data.disk.total));
  } else {
    meter("disk", null);
    value("diskSize", "—");
  }
  updateProcesses(data.processes);
  updateNetwork(data.network, data.sampledAt);
  if (data.cpu != null && data.sampledAt !== lastSample) updateChart(data.cpu);
  lastSample = data.sampledAt;
  statusLine.textContent = `Updated ${new Date(lastSample).toLocaleTimeString()}`;
}

async function refresh() {
  if (document.hidden || refreshing) return;
  refreshing = true;
  try {
    const response = await fetch("/metrics", { signal: AbortSignal.timeout(5000) });
    if (!response.ok) throw new Error("Metrics unavailable");
    render(await response.json());
  } catch {
    statusLine.textContent = lastSample ? "Metrics unavailable · showing last reading" : "Metrics unavailable";
  } finally {
    refreshing = false;
    if (!document.hidden) timer = setTimeout(refresh, refreshMs);
  }
}

fit();
addOpacityControl();
window.addEventListener("resize", fit);
statusLine.textContent = "Reading system metrics…";
footer.textContent = "Live · 20s refresh";
statusLine.style.visibility = footer.style.visibility = "visible";
document.addEventListener("visibilitychange", () => {
  clearTimeout(timer);
  if (!document.hidden) refresh();
});
refresh();
