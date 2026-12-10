#!/usr/bin/env python3
import argparse
import json
import socket
import time

try:
    import tkinter as tk
    from tkinter import ttk
except ImportError:
    print("tkinter is required for the manual GUI")
    raise SystemExit(1)


class GalvoControlApp:
    def __init__(self, root: tk.Tk, address: str, offset_ns: int):
        self.root = root
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setblocking(False)
        self.epoch = 0
        self.last_target_sent_ns = 0
        self.root.title("Galvo Node Control")
        self.root.geometry("900x650")

        self.target_var = tk.StringVar(value=address)
        self.offset_var = tk.StringVar(value=str(offset_ns))
        self.x_var = tk.DoubleVar(value=0.0)
        self.y_var = tk.DoubleVar(value=0.0)
        self.laser_var = tk.BooleanVar(value=False)
        self.auto_apply_var = tk.BooleanVar(value=False)

        self._build_ui()
        self.poll_status()

    def _build_ui(self) -> None:
        top = ttk.Frame(self.root, padding=8)
        top.grid(column=0, row=0, sticky="ew")
        top.columnconfigure(1, weight=1)

        ttk.Label(top, text="Target host:port").grid(column=0, row=0, sticky="w")
        ttk.Entry(top, textvariable=self.target_var, width=28).grid(column=1, row=0, sticky="ew")

        ttk.Label(top, text="Age adjust ns").grid(column=2, row=0, sticky="e")
        ttk.Entry(top, textvariable=self.offset_var, width=14).grid(column=3, row=0, sticky="e")

        controls = ttk.LabelFrame(self.root, text="Manual target", padding=8)
        controls.grid(column=0, row=1, sticky="ew", padx=8, pady=4)
        controls.columnconfigure(1, weight=1)

        ttk.Label(controls, text="X").grid(column=0, row=0, sticky="w")
        self.x_scale = ttk.Scale(
            controls,
            from_=-1.0,
            to=1.0,
            variable=self.x_var,
            orient="horizontal",
            command=lambda _value: self.on_target_changed(),
        )
        self.x_scale.grid(column=1, row=0, columnspan=3, sticky="ew")

        ttk.Label(controls, text="Y").grid(column=0, row=1, sticky="w")
        self.y_scale = ttk.Scale(
            controls,
            from_=-1.0,
            to=1.0,
            variable=self.y_var,
            orient="horizontal",
            command=lambda _value: self.on_target_changed(),
        )
        self.y_scale.grid(column=1, row=1, columnspan=3, sticky="ew")

        ttk.Checkbutton(
            controls,
            text="Laser",
            variable=self.laser_var,
            command=lambda: self.on_target_changed(),
        ).grid(column=1, row=2, sticky="w")

        ttk.Checkbutton(
            controls,
            text="Apply while moving",
            variable=self.auto_apply_var,
        ).grid(column=2, row=2, sticky="e")

        buttons = ttk.Frame(controls)
        buttons.grid(column=0, row=2, sticky="w")
        ttk.Button(buttons, text="Apply", command=self.send_current).grid(column=0, row=0, padx=2)
        ttk.Button(buttons, text="Status", command=lambda: self.send_current(status_only=True)).grid(column=1, row=0, padx=2)
        ttk.Button(buttons, text="Park", command=self.park).grid(column=2, row=0, padx=2)

        output = ttk.LabelFrame(self.root, text="GalvoStatus", padding=8)
        output.grid(column=0, row=2, sticky="nsew", padx=8, pady=4)
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(2, weight=1)
        output.columnconfigure(0, weight=1)
        output.rowconfigure(0, weight=1)

        self.status_text = tk.Text(output, height=14, wrap="none")
        self.status_text.grid(column=0, row=0, sticky="nsew")
        status_scroll = ttk.Scrollbar(output, orient="vertical", command=self.status_text.yview)
        status_scroll.grid(column=1, row=0, sticky="ns")
        self.status_text.configure(yscrollcommand=status_scroll.set)

        log_frame = ttk.LabelFrame(self.root, text="Events", padding=8)
        log_frame.grid(column=0, row=3, sticky="nsew", padx=8, pady=4)
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)

        self.log_text = tk.Text(log_frame, height=7, wrap="none")
        self.log_text.grid(column=0, row=0, sticky="nsew")
        log_scroll = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        log_scroll.grid(column=1, row=0, sticky="ns")
        self.log_text.configure(yscrollcommand=log_scroll.set)

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def parse_address(self) -> tuple[str, int] | None:
        value = self.target_var.get().strip()
        if not value:
            return None
        if ":" not in value:
            host, port_text = value, "9001"
        else:
            host, port_text = value.rsplit(":", 1)
        try:
            port = int(port_text)
        except ValueError:
            self.log(f"invalid port: {port_text}")
            return None
        return (host, port)

    def resolve_address(self, addr: tuple[str, int]) -> tuple[str, int] | None:
        try:
            infos = socket.getaddrinfo(addr[0], addr[1], type=socket.SOCK_DGRAM)
        except OSError as exc:
            self.log(f"invalid target address: {exc}")
            return None
        for family, _, _, _, sockaddr in infos:
            if family == socket.AF_INET:
                return (str(sockaddr[0]), int(sockaddr[1]))
        self.log("invalid target address: no IPv4 address found")
        return None

    def current_values(self) -> tuple[float, float, bool]:
        x = max(-1.0, min(1.0, float(self.x_var.get())))
        y = max(-1.0, min(1.0, float(self.y_var.get())))
        return x, y, bool(self.laser_var.get())

    def on_target_changed(self) -> None:
        if self.auto_apply_var.get():
            self.send_current()

    def send_current(self, status_only: bool = False) -> None:
        addr = self.parse_address()
        if addr is None:
            self.log("send failed: empty target address")
            return
        sockaddr = self.resolve_address(addr)
        if sockaddr is None:
            return
        try:
            offset_ns = int(self.offset_var.get().strip() or "0")
        except ValueError:
            self.log("invalid age adjust ns, using 0")
            offset_ns = 0

        x, y, laser = self.current_values()
        if status_only:
            laser = False
        self.epoch += 1
        sent_ns = time.time_ns() + offset_ns
        target = {
            "x": x,
            "y": y,
            "laser": laser,
            "epoch": self.epoch,
            "sent_ns": sent_ns,
        }
        try:
            self.sock.sendto(json.dumps(target).encode("utf-8"), sockaddr)
            self.last_target_sent_ns = sent_ns
            self.log(f"send epoch={self.epoch} x={x:.3f} y={y:.3f} laser={str(laser).lower()}")
        except OSError as exc:
            self.log(f"send failed: {exc}")

    def park(self) -> None:
        auto = self.auto_apply_var.get()
        self.auto_apply_var.set(False)
        self.x_var.set(0.0)
        self.y_var.set(0.0)
        self.laser_var.set(False)
        self.auto_apply_var.set(auto)
        self.send_current()

    def poll_status(self) -> None:
        received = 0
        while received < 100:
            try:
                data, _peer = self.sock.recvfrom(4096)
            except BlockingIOError:
                break
            except OSError as exc:
                self.log(f"status receive failed: {exc}")
                break
            received += 1
            try:
                status = json.loads(data.decode("utf-8"))
            except Exception as exc:
                self.log(f"bad status JSON: {exc}: {data[:120]!r}")
            else:
                self.update_status(status)
        self.root.after(100, self.poll_status)

    def update_status(self, status: dict) -> None:
        decisions = status.get("decisions", {})
        age_text = ""
        if status.get("epoch") == self.epoch and self.last_target_sent_ns:
            age = int(status.get("timestamp_ns", 0)) - self.last_target_sent_ns
            if age < 0:
                age = 0
            age_text = f"target age estimate: {age / 1_000_000.0:.1f} ms\n"

        lines = [
            age_text,
            f"laser_on: {status.get('laser_on')}",
            f"laser_off_reason: {status.get('laser_off_reason')}",
            f"kill_switch_pressed: {status.get('kill_switch_pressed')}",
            f"clock_valid: {status.get('clock_valid')}",
            f"clock_offset_ns: {status.get('clock_offset_ns')}",
            f"epoch: {status.get('epoch')}",
            f"sequence: {status.get('sequence')}",
            f"timestamp_ns: {status.get('timestamp_ns')}",
            f"underruns: {status.get('underruns')}",
            f"short_writes: {status.get('short_writes')}",
            f"decisions: {json.dumps(decisions)}",
            "",
            json.dumps(status, indent=2),
        ]
        self.status_text.delete("1.0", "end")
        self.status_text.insert("1.0", "\n".join([line for line in lines if line is not None]))

    def log(self, message: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        self.log_text.insert("end", f"{stamp}  {message}\n")
        self.log_text.see("end")

    def on_close(self) -> None:
        self.sock.close()
        self.root.destroy()


def main() -> None:
    parser = argparse.ArgumentParser(description="Manual UDP control/status GUI for galvo-node")
    parser.add_argument("--address", default="rp4:9001", help="galvo-node UDP address")
    parser.add_argument("--offset-ns", default="0", help="added to sent_ns to compensate clock skew")
    args = parser.parse_args()

    root = tk.Tk()
    GalvoControlApp(root, args.address, args.offset_ns)
    root.mainloop()


if __name__ == "__main__":
    main()
