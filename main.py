# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#   "requests>=2.32,<3",
#   "beautifulsoup4>=4.12,<5",
#   "numpy>=2.0,<3",
#   "PyYAML>=6.0,<7",
#   "tqdm>=4.66,<5",
#   "tokenizers>=0.20,<1",
#   "torch>=2.4,<3",
#   "fastapi>=0.115,<1",
#   "uvicorn[standard]>=0.30,<1",
#   "python-multipart>=0.0.18,<1",
# ]
# ///
"""Start the Model Studio FastAPI backend with `uv run main.py`."""

import argparse


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="Backend bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Backend port (default: 8000)")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Port must be between 1 and 65535")

    import uvicorn

    print(f"Model Studio backend: http://{args.host}:{args.port}\nAPI docs: http://{args.host}:{args.port}/docs", flush=True)
    uvicorn.run("backend.app:app", host=args.host, port=args.port, workers=1, reload=False)


if __name__ == "__main__":
    raise SystemExit(main())
