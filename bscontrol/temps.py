"""CPU / GPU temperatures for smart speed, read without waking a sleeping dGPU."""

import shutil
import subprocess
import threading
import time
from pathlib import Path

CPU_DRIVERS = ("k10temp", "zenpower", "coretemp")
CPU_LABELS = ("Tctl", "Tdie", "Package id 0")
NVIDIA_POLL = 3  # seconds
NVIDIA_IDLE_POLL = 15  # while idle, so the queries don't keep the card from suspending


def _read(p):
    try:
        return int(Path(p).read_text()) / 1000
    except (OSError, ValueError):
        return None


def _labels(hwmon):
    for lbl in sorted(hwmon.glob("temp*_label")):
        try:
            yield lbl.read_text().strip(), _read(str(lbl).replace("_label", "_input"))
        except OSError:
            continue


class Sensors:
    def __init__(self):
        self._nv_temp = None
        self._nv_next = 0.0
        self._nv_thread = None

    def cpu(self):
        best = None
        for h in Path("/sys/class/hwmon").glob("hwmon*"):
            try:
                name = (h / "name").read_text().strip()
            except OSError:
                continue
            if name not in CPU_DRIVERS:
                continue
            temps = dict(_labels(h))
            for lbl in CPU_LABELS:
                if temps.get(lbl) is not None:
                    return temps[lbl]
            best = best or _read(h / "temp1_input")
        return best

    def gpu(self):
        """Hottest GPU we can see: EC-reported GPU temp (laptop platform drivers), amdgpu,
        and NVIDIA through nvidia-smi only while the card is already awake."""
        vals = []
        ec_gpu = False
        for h in Path("/sys/class/hwmon").glob("hwmon*"):
            try:
                name = (h / "name").read_text().strip()
            except OSError:
                continue
            for lbl, v in _labels(h):
                if v is None:
                    continue
                if lbl.upper() == "GPU":
                    vals.append(v)
                    ec_gpu = True
                elif name == "amdgpu" and lbl == "edge":
                    vals.append(v)
        nv = None if ec_gpu else self._nvidia()
        if nv is not None:
            vals.append(nv)
        return max(vals) if vals else None

    def _nvidia(self):
        """Last known temperature; the query runs in a thread because nvidia-smi can take seconds."""
        if time.monotonic() >= self._nv_next and not (self._nv_thread and self._nv_thread.is_alive()):
            self._nv_thread = threading.Thread(target=self._poll_nvidia, daemon=True)
            self._nv_thread.start()
        return self._nv_temp

    def _poll_nvidia(self):
        v = None
        wait = NVIDIA_POLL
        awake = False
        for d in Path("/sys/bus/pci/devices").glob("*"):
            try:
                if (d / "vendor").read_text().strip() == "0x10de" and \
                        (d / "class").read_text().startswith("0x03"):
                    awake = awake or (d / "power/runtime_status").read_text().strip() == "active"
            except OSError:
                continue
        if awake and shutil.which("nvidia-smi"):
            try:
                out = subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu,utilization.gpu",
                                      "--format=csv,noheader,nounits"],
                                     capture_output=True, text=True, timeout=2).stdout
                rows = [line.split(", ") for line in out.splitlines()]
                v = max(float(temp) for temp, _ in rows)
                if all(load == "0" for _, load in rows):
                    wait = NVIDIA_IDLE_POLL
            except (OSError, ValueError, subprocess.SubprocessError):
                v = None
        self._nv_temp = v
        self._nv_next = time.monotonic() + wait

    def read(self):
        return self.cpu(), self.gpu()
