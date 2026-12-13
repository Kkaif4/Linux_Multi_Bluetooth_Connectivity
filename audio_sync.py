#!/usr/bin/env python3
import re
import subprocess
import tkinter as tk
from tkinter import messagebox, ttk

SINK_NAME = "multi_bt_sync"
SINK_DESC = "Multi_Synced_Audio"
ADJUST_TIME = "2"
LATENCY_MSEC = "100"


def run_cmd(cmd):
    res = subprocess.run(cmd, capture_output=True, text=True)
    return res.stdout.strip(), res.stderr.strip(), res.returncode


def get_sinks():
    """Return active non-combined sinks with description and volume percentage."""
    out, _, _ = run_cmd(["pactl", "list", "sinks"])
    sinks = []
    current = {}

    for line in out.splitlines():
        line = line.strip()
        if line.startswith("Sink #"):
            if current and current.get("name") != SINK_NAME:
                sinks.append(current)
            current = {"volume": 100}
        elif line.startswith("Name:"):
            current["name"] = line.split(":", 1)[1].strip()
        elif line.startswith("Description:"):
            current["desc"] = line.split(":", 1)[1].strip()
        elif line.startswith("Volume:"):
            match = re.search(r"(\d+)%", line)
            if match:
                current["volume"] = int(match.group(1))

    if current and current.get("name") != SINK_NAME:
        sinks.append(current)
    return sinks


def unload_existing_combine():
    """Remove any active combined sink created by this script."""
    out, _, _ = run_cmd(["pactl", "list", "short", "modules"])
    for line in out.splitlines():
        if "module-combine-sink" in line and f"sink_name={SINK_NAME}" in line:
            mod_id = line.split()[0]
            run_cmd(["pactl", "unload-module", mod_id])


def move_active_streams_to_sink(target_sink):
    """Route currently playing audio streams to the target sink."""
    out, _, _ = run_cmd(["pactl", "list", "short", "sink-inputs"])
    for line in out.splitlines():
        parts = line.split()
        if parts:
            run_cmd(["pactl", "move-sink-input", parts[0], target_sink])


class AudioSyncApp:

    def __init__(self, root):
        self.root = root
        self.root.title("Multi-Device Audio Sync")
        self.root.geometry("480x420")
        self.root.configure(padx=14, pady=14)

        self.device_vars = {}

        tk.Label(
            root,
            text="Select Audio Outputs to Sync:",
            font=("Sans", 11, "bold"),
        ).pack(anchor="w", pady=(0, 8))

        self.list_frame = tk.Frame(root)
        self.list_frame.pack(fill="both", expand=True)

        btn_frame = tk.Frame(root)
        btn_frame.pack(fill="x", pady=(12, 0))

        tk.Button(
            btn_frame, text="Refresh", command=self.refresh_devices, width=10
        ).pack(side="left")

        tk.Button(
            btn_frame, text="Stop Sync", command=self.stop_sync, width=10
        ).pack(side="left", padx=8)

        tk.Button(
            btn_frame,
            text="Sync Selected",
            command=self.sync_selected,
            bg="#2b7de9",
            fg="white",
            font=("Sans", 10, "bold"),
        ).pack(side="right", fill="x", expand=True)

        self.status_var = tk.StringVar(
            value=f"Buffer: {LATENCY_MSEC}ms | Adjust: {ADJUST_TIME}s"
        )
        tk.Label(
            root, textvariable=self.status_var, fg="#555555", anchor="w"
        ).pack(fill="x", pady=(8, 0))

        self.refresh_devices()

    def refresh_devices(self):
        for widget in self.list_frame.winfo_children():
            widget.destroy()
        self.device_vars.clear()

        sinks = get_sinks()
        if not sinks:
            tk.Label(self.list_frame, text="No audio sinks found.").pack(
                pady=20
            )
            return

        for sink in sinks:
            name = sink["name"]
            desc = sink.get("desc", name)
            vol = sink.get("volume", 100)

            row = tk.Frame(self.list_frame, pady=4)
            row.pack(fill="x")

            var = tk.BooleanVar(value="bluez" in name)
            self.device_vars[name] = var

            tk.Checkbutton(
                row,
                text=desc,
                variable=var,
                anchor="w",
                font=("Sans", 10),
            ).pack(side="left", fill="x", expand=True)

            ttk.Scale(
                row,
                from_=0,
                to=150,
                value=vol,
                length=110,
                command=lambda val, s=name: self.set_vol(s, val),
            ).pack(side="right")

        self.status_var.set(
            f"Found {len(sinks)} output device(s) | {LATENCY_MSEC}ms buffer"
        )

    def set_vol(self, sink_name, val):
        pct = int(float(val))
        run_cmd(["pactl", "set-sink-volume", sink_name, f"{pct}%"])

    def sync_selected(self):
        selected = [
            name for name, var in self.device_vars.items() if var.get()
        ]
        if len(selected) < 2:
            messagebox.showwarning(
                "Select Devices", "Select at least 2 devices to sync."
            )
            return

        unload_existing_combine()

        slaves = ",".join(selected)
        _, err, code = run_cmd([
            "pactl",
            "load-module",
            "module-combine-sink",
            f"sink_name={SINK_NAME}",
            f"sink_properties=device.description={SINK_DESC}",
            f"slaves={slaves}",
            f"adjust_time={ADJUST_TIME}",
            f"latency_msec={LATENCY_MSEC}",
        ])

        if code != 0:
            messagebox.showerror("Error", f"Failed to combine sinks:\n{err}")
            return

        run_cmd(["pactl", "set-default-sink", SINK_NAME])
        move_active_streams_to_sink(SINK_NAME)
        self.status_var.set(
            f"Synced {len(selected)} devices ({LATENCY_MSEC}ms buffer, {ADJUST_TIME}s adjust)."
        )

    def stop_sync(self):
        unload_existing_combine()
        self.status_var.set("Stopped sync and removed combined sink.")


if __name__ == "__main__":
    root = tk.Tk()
    app = AudioSyncApp(root)
    root.mainloop()
