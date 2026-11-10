"""Run both local services; Ctrl+C stops them and their active workers."""
import importlib.util
import argparse
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def port_in_use(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frontend-port", type=int, default=3000)
    parser.add_argument("--backend-port", type=int, default=8000)
    args = parser.parse_args()
    if not all(1 <= port <= 65535 for port in (args.frontend_port, args.backend_port)):
        parser.error("Ports must be between 1 and 65535")
    if args.frontend_port == args.backend_port:
        parser.error("Frontend and backend need different ports")
    if importlib.util.find_spec("fastapi") is None:
        raise SystemExit("Install requirements.txt and run this script with that Python environment. See README.md.")
    npm = shutil.which("npm")
    if not npm or not (ROOT / "frontend" / "node_modules").is_dir():
        raise SystemExit("Install Node.js and run `npm ci --prefix frontend` first.")
    if port_in_use(args.backend_port):
        raise SystemExit(f"Backend port {args.backend_port} is occupied. Stop the existing backend or choose --backend-port and --frontend-port.")
    reuse_frontend = False
    if port_in_use(args.frontend_port):
        try:
            with urlopen(f"http://127.0.0.1:{args.frontend_port}", timeout=5) as response:
                reuse_frontend = b"<title>Model Studio" in response.read()
        except OSError:
            pass
        if not reuse_frontend or args.backend_port != 8000:
            raise SystemExit(f"Frontend port {args.frontend_port} is occupied. Choose a free --frontend-port.")
        print(f"Using the existing Model Studio frontend on port {args.frontend_port}.", flush=True)
    services = []
    try:
        services.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.app:app", "--host", "127.0.0.1", "--port", str(args.backend_port)], cwd=ROOT, start_new_session=True))
        environment = {**os.environ, "BACKEND_URL": f"http://127.0.0.1:{args.backend_port}"}
        if not reuse_frontend:
            services.append(subprocess.Popen([npm, "run", "dev", "--", "--port", str(args.frontend_port)], cwd=ROOT / "frontend", env=environment, start_new_session=True))
        print(f"\nModel Studio: http://127.0.0.1:{args.frontend_port}\nAPI docs: http://127.0.0.1:{args.backend_port}/docs\nCtrl+C stops services started by this command.\n", flush=True)
        while all(process.poll() is None for process in services):
            time.sleep(0.5)
        raise SystemExit("A service stopped. Review the output above for errors.")
    except KeyboardInterrupt:
        print("\nStopping Model Studio…", flush=True)
    finally:
        for process in services:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
        for process in services:
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()


if __name__ == "__main__":
    main()
