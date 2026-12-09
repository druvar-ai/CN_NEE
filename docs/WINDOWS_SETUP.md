# Windows 11 Setup & Optional WSL2 Mininet Guide

## Native Windows 11 Setup (Primary Mode)

NEE is engineered to run natively on Windows 11 without requiring administrator privileges, Docker, or Linux virtual machines.

### Requirements
- **Windows 11** (64-bit)
- **Python 3.12+** (ensure `python` or `py -3.12` is on `PATH`)
- **Node.js 20+ LTS** and **npm**
- **Git** (optional, for version control)

### Running the Application
1. Copy `.env.example` to `.env` if you want custom ports, database path, or evaluation limits.
2. Run `start.bat` from the repository root.
3. Open `http://localhost:5173` in your browser.

---

## Optional Packet-Level Emulation Mode (Mininet via WSL2 / Ubuntu)

Mininet requires Linux network namespaces and Open vSwitch kernel modules, so it does **not** run natively on Windows 11. NEE's graph simulation engine provides reproducible flow-level evaluation directly on Windows, while Mininet can optionally be used in WSL2 for packet-level verification of exported topologies.

### WSL2 / Ubuntu Setup Steps
1. Open PowerShell and install Ubuntu on WSL2 (if not already installed):
   ```powershell
   wsl --install -d Ubuntu-22.04
   ```
2. Inside the WSL2 Ubuntu shell, install Mininet and Python tools:
   ```bash
   sudo apt-get update
   sudo apt-get install -y mininet openvswitch-switch iputils-ping iperf3 python3-pip
   sudo service openvswitch-switch start
   ```
3. Export a topology JSON from NEE's **Topology Designer** (`GET /api/topology/{id}/export`) and map its nodes/links (`bandwidth_mbps`, `latency_ms`) into a Mininet `TCLink` script inside WSL2 to validate real `ping` RTTs and `iperf3` throughput against NEE's simulated estimates.

> **Important Distinction**: NEE never represents graph-based flow simulation as packet-level Mininet emulation. All UI labels and API responses explicitly report simulation outputs as deterministic flow-model estimates.
