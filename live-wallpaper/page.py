"""Render the existing wallpaper layout with live system panels."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from build_wallpaper import AMBER, BOLD, COLS, CYAN, DIM, GREEN, H, W, Panel, build, build_columns


def metric(field, label, color=DIM):
    return (
        f'<div class="row"><span class="k" style="width:150px;color:{color}">{label}</span>'
        f'<span class="v" data-field="{field}">—</span></div>'
    )


def meter(field, label, color):
    return (
        f'<div class="bar-row"><span class="bl">{label}</span>'
        f'<span class="bt"><i data-meter="{field}" style="width:0;background:{color}"></i></span>'
        f'<span class="bv" data-field="{field}" style="color:{BOLD}">—</span></div>'
    )


def render(core_count, process_count):
    columns = build_columns()
    system = [
        ("os", "OS"), ("arch", "Architecture"), ("cpuModel", "Processor"),
        ("coreCount", "Logical CPUs"), ("uptime", "Uptime"),
    ]
    cores = "".join(meter(f"core{index}", f"CPU {index + 1}", CYAN) for index in range(core_count))
    chart = (
        '<svg class="spark" width="520" height="56" viewBox="0 0 520 56" aria-hidden="true">'
        '<path d="M0 55H520 M0 28H520 M0 1H520" stroke="#4DD8FF" opacity=".16"/>'
        f'<polyline id="cpu-history" fill="none" stroke="{GREEN}" stroke-width="2"/>'
        f'<circle id="cpu-current" r="3" fill="{GREEN}" visibility="hidden"/></svg>'
    )
    network_chart = (
        '<svg class="spark" width="520" height="76" viewBox="0 0 520 76" aria-hidden="true">'
        f'<text x="519" y="12" text-anchor="end" fill="{DIM}" font-size="12" id="network-scale"></text>'
        f'<path d="M0 20H520 M0 45H520 M0 70H520" stroke="{CYAN}" opacity=".25"/>'
        f'<polyline id="rx-history" fill="none" stroke="{CYAN}" stroke-width="2"/>'
        f'<polyline id="tx-history" fill="none" stroke="{AMBER}" stroke-width="2" stroke-dasharray="5 3"/>'
        f'<circle id="rx-current" r="3" fill="{CYAN}" visibility="hidden"/>'
        f'<circle id="tx-current" r="2" fill="{AMBER}" visibility="hidden"/></svg>'
    )
    process_header = (
        '<div class="row process"><span class="v">Process</span>'
        '<span class="process-pid">PID</span><span class="process-cpu">CPU</span></div>'
    )
    process_rows = "".join(
        '<div class="row process">'
        f'<span class="v" data-field="processName{index}">—</span>'
        f'<span class="process-pid" data-field="processPid{index}">—</span>'
        f'<span class="process-cpu" data-field="processCpu{index}">—</span></div>'
        for index in range(process_count)
    )
    references = columns[-1][-2:]
    system_panels = [
        Panel("System · Live", "".join(metric(*row) for row in system), len(system)),
        Panel("CPU Usage", meter("cpu", "Total", GREEN) + chart + cores, core_count + 1, AMBER, extra=56),
        Panel(
            "Memory",
            meter("memory", "Available est.", GREEN) + metric("memoryDetails", "Free / Total"),
            2, GREEN,
        ),
        Panel("Disk · Home volume", meter("disk", "Available", CYAN) + metric("diskSize", "Capacity"), 2),
        Panel(
            "Network · Wi-Fi / Ethernet",
            metric("rx", "RX · Download", CYAN) + metric("tx", "TX · Upload", AMBER) + network_chart,
            2, AMBER, extra=76,
        ),
        Panel("Top Processes", process_header + process_rows, process_count + 1, GREEN),
        *references,
    ]
    columns[-2:] = [system_panels, columns[-2]]
    widths = [*COLS[:-2], COLS[-1], COLS[-2]]
    html = build(("System Monitor", columns), transparent=True, column_widths=widths)
    live_css = """
html,body{width:100%;height:100%}
.wrap{position:absolute;left:50%;top:50%;
 transform:translate(-50%,-50%) scale(var(--wallpaper-scale,1))}
.pbody{background:rgba(5,7,10,var(--text-opacity-overlay,.435))}
.bar-row .bl{width:150px}
.bar-row .bv{width:154px}
.topbar .right,.botbar .right{visibility:hidden}
.botbar{position:relative}
.opacity-control{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);
 display:flex;align-items:center;gap:11px;color:#A8B3BE;font-size:14px;white-space:nowrap}
.opacity-control output{width:4ch;text-align:right;color:#4DD8FF;font-weight:700}
.opacity-control input{appearance:none;-webkit-appearance:none;width:144px;height:24px;
 background:transparent;cursor:pointer;accent-color:#4DD8FF}
.opacity-control input::-webkit-slider-runnable-track{height:4px;border-radius:3px;
 background:linear-gradient(to right,#4DD8FF var(--opacity-fill,43.5%),rgba(77,216,255,.22) 0)}
.opacity-control input::-webkit-slider-thumb{appearance:none;-webkit-appearance:none;
 width:12px;height:12px;margin-top:-4px;border:1px solid #4DD8FF;border-radius:50%;
 background:#0C1117}
.opacity-control input::-moz-range-track{height:4px;border-radius:3px;
 background:linear-gradient(to right,#4DD8FF var(--opacity-fill,43.5%),rgba(77,216,255,.22) 0)}
.opacity-control input::-moz-range-thumb{width:10px;height:10px;border:1px solid #4DD8FF;
 border-radius:50%;background:#0C1117}
.opacity-control input:focus-visible{outline:1px solid #4DD8FF;outline-offset:3px;border-radius:4px}
.process .v{flex:1;min-width:0;text-overflow:ellipsis}
.process-pid,.process-cpu{width:82px;text-align:right;flex:none}
.process-pid{color:#A8B3BE}
.process-cpu{color:#FFC24B}
"""
    opacity_control = (
        '<div class="opacity-control"><label for="text-opacity">Opacity</label>'
        '<input id="text-opacity" type="range" min="8" max="100" value="48">'
        '<output for="text-opacity" id="text-opacity-value">48%</output></div>'
    )
    botbar = '<div class="botbar">'
    script = f'<script src="/dashboard.js" data-width="{W}" data-height="{H}"></script>'
    return (
        html.replace("</style>", f"{live_css}</style>")
        .replace(botbar, botbar + opacity_control, 1)
        .replace("</body>", f"{script}</body>")
    )


if __name__ == "__main__":
    sys.stdout.buffer.write(render(int(sys.argv[1]), int(sys.argv[2])).encode("utf-8"))
