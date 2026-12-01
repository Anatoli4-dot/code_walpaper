import { execFile, execFileSync } from "node:child_process";
import { readFile, statfs } from "node:fs/promises";
import { createServer } from "node:http";
import { arch, cpus, freemem, homedir, platform, release, totalmem, uptime } from "node:os";
import { basename } from "node:path";
import { fileURLToPath } from "node:url";
import { setTimeout as sleep } from "node:timers/promises";
import { promisify } from "node:util";

const port = Number(process.env.WALLPAPER_PORT ?? 8765);
const limits = { maxCores: 24, maxProcesses: 8, cacheMs: 19_000, maxSampleGapMs: 40_000 };
const runCommand = promisify(execFile);
const commandOptions = { env: { ...process.env, LC_ALL: "C" }, timeout: 2500 };
const processors = cpus();
const processor = processors[0]?.model.trim() || "—";
const osLabel = platform() === "darwin"
  ? `macOS ${execFileSync("/usr/bin/sw_vers", ["-productVersion"], { encoding: "utf8" }).trim()}`
  : `${platform()} ${release()}`;
const page = execFileSync(process.env.WALLPAPER_PYTHON || "python3", [
  fileURLToPath(new URL("page.py", import.meta.url)),
  Math.min(processors.length, limits.maxCores).toString(),
  limits.maxProcesses.toString(),
], { maxBuffer: 4 * 1024 * 1024 });
const client = await readFile(new URL("dashboard.js", import.meta.url));

let baseline;
let networkBaseline;
let cached;
let inFlight;

function cpuSample() {
  const cores = cpus().map(({ times }) => {
    const { idle, user, nice, sys, irq } = times;
    return { idle, total: idle + user + nice + sys + irq };
  });
  return { time: performance.now(), cores };
}

function cpuPercent(busy, total) {
  return total > 0 ? Math.round(100 * Math.max(0, Math.min(busy / total, 1))) : null;
}

async function readProcesses() {
  const { stdout } = await runCommand("/bin/ps", ["-axo", "pid=,pcpu=,comm="], commandOptions);
  const processes = [];
  for (const line of stdout.split("\n")) {
    const match = line.match(/^\s*(\d+)\s+(\d+(?:\.\d+)?)\s+(.+)$/);
    if (!match) continue;
    const [, pid, cpu, command] = match;
    processes.push({ pid: Number(pid), cpu: Number(cpu), name: basename(command.trim()) });
  }
  return processes.sort((a, b) => b.cpu - a.cpu || a.pid - b.pid).slice(0, limits.maxProcesses);
}

async function readNetwork() {
  if (platform() !== "darwin") return null;
  const { stdout } = await runCommand("/usr/sbin/netstat", ["-ibn"], commandOptions);
  const interfaces = new Map();
  for (const line of stdout.split("\n")) {
    // One link-level row per Ethernet/Wi-Fi interface, with counters at the end.
    const match = line.match(/^\s*(en\d+)\*?\s+\d+\s+<Link#\d+>/);
    if (!match) continue;
    const counters = line.trim().split(/\s+/).slice(-7);
    if (/^\d+$/.test(counters[2]) && /^\d+$/.test(counters[5])) {
      interfaces.set(match[1], { rx: Number(counters[2]), tx: Number(counters[5]) });
    }
  }
  if (!interfaces.size) return null;

  const now = performance.now();
  const previous = networkBaseline;
  networkBaseline = { time: now, interfaces };
  const elapsed = now - (previous?.time ?? now);
  if (elapsed <= 0 || elapsed > limits.maxSampleGapMs) return null;
  let rx = 0;
  let tx = 0;
  let matched = 0;
  for (const [name, counters] of interfaces) {
    const before = previous.interfaces.get(name);
    if (!before || counters.rx < before.rx || counters.tx < before.tx) continue;
    rx += counters.rx - before.rx;
    tx += counters.tx - before.tx;
    matched++;
  }
  return matched ? { rx: rx * 1000 / elapsed, tx: tx * 1000 / elapsed } : null;
}

async function readMemory() {
  const total = totalmem();
  const fallback = { free: freemem(), available: null, total };
  if (platform() !== "darwin") return fallback;

  const { stdout } = await runCommand("/usr/bin/vm_stat", [], commandOptions).catch(() => ({ stdout: "" }));
  const pageSize = Number(stdout.match(/page size of (\d+) bytes/)?.[1]);
  const counts = new Map(Array.from(
    stdout.matchAll(/^(Pages free|File-backed pages|Pages purgeable):\s+(\d+)\./gm),
    ([, name, count]) => [name, Number(count)],
  ));
  if (!pageSize || counts.size !== 3) return fallback;

  // Estimate what can be reused from unused, file-backed, and purgeable pages.
  // vm_stat reports speculative pages separately from "Pages free".
  const free = counts.get("Pages free") * pageSize;
  const reusable = (counts.get("File-backed pages") + counts.get("Pages purgeable")) * pageSize;
  return { free, available: Math.min(total, free + reusable), total };
}

async function collect() {
  const extras = Promise.all([
    statfs(homedir()).catch(() => null),
    readProcesses().catch(() => null),
    readNetwork().catch(() => null),
    readMemory(),
  ]);
  let current = cpuSample();
  let previous = baseline;
  if (!previous || current.time - previous.time > limits.maxSampleGapMs) {
    previous = current;
    await sleep(500);
    current = cpuSample();
  }
  baseline = current;
  let busySum = 0;
  let totalSum = 0;
  const cores = current.cores.map((core, index) => {
    const before = previous.cores[index];
    if (!before) return null;
    const total = core.total - before.total;
    const idle = core.idle - before.idle;
    if (total <= 0 || idle < 0 || idle > total) return null;
    const busy = total - idle;
    busySum += busy;
    totalSum += total;
    return cpuPercent(busy, total);
  });
  const [disk, processes, network, memory] = await extras;
  return {
    sampledAt: Date.now(),
    os: osLabel,
    arch: arch(),
    cpuModel: processor,
    coreCount: current.cores.length,
    uptime: uptime(),
    cpu: cpuPercent(busySum, totalSum),
    cores: cores.slice(0, limits.maxCores),
    memory,
    disk: disk && { free: disk.bavail * disk.bsize, total: disk.blocks * disk.bsize },
    processes,
    network,
  };
}

function metrics() {
  if (cached && Date.now() - cached.sampledAt < limits.cacheMs) return cached;
  inFlight ??= collect().then(sample => {
    cached = sample;
    return sample;
  }).finally(() => { inFlight = undefined; });
  return inFlight;
}

function send(response, status, type, body) {
  response.writeHead(status, { "Content-Type": type, "Cache-Control": "no-store" });
  response.end(body);
}

const server = createServer(async (request, response) => {
  if (request.headers.host !== `127.0.0.1:${server.address().port}`) {
    return send(response, 403, "text/plain; charset=utf-8", "Use the displayed local address");
  }
  if (request.method === "GET") {
    switch (request.url) {
      case "/":
        return send(response, 200, "text/html; charset=utf-8", page);
      case "/dashboard.js":
        return send(response, 200, "text/javascript; charset=utf-8", client);
      case "/metrics":
        try {
          return send(response, 200, "application/json", JSON.stringify(await metrics()));
        } catch (error) {
          console.error("Could not read system metrics:", error.message);
          return send(response, 503, "text/plain; charset=utf-8", "Metrics unavailable");
        }
    }
  }
  send(response, 404, "text/plain; charset=utf-8", "Not found");
});

server.listen(port, "127.0.0.1", () => {
  console.log(`Live wallpaper: http://127.0.0.1:${server.address().port}/`);
});
