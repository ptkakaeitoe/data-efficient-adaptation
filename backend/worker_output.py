"""Mirror scraping worker output to the terminal and its saved job log."""
import sys


def relay_output(process, log_path, identifier):
    with process.stdout as stream, log_path.open("a", encoding="utf-8") as log:
        for line in stream:
            log.write(line)
            log.flush()
            try:
                sys.stdout.write(f"[scrape:{identifier[:8]}] {line}")
                sys.stdout.flush()
            except (OSError, ValueError):
                # A closed terminal must not prevent the dashboard log from saving.
                pass
