#!/usr/bin/env python3
"""Watchdog for Kimi Bridge - monitors logs and restarts browser on 422/529 errors."""
import re
import subprocess
import sys
import time

LOG_PATTERNS = [
    r"upstream error: 422",
    r"upstream error: 529",
    r"HTTP 422",
    r"HTTP 529",
]

def check_logs(since):
    """Check only new logs for error patterns."""
    try:
        since_text = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(since))
        result = subprocess.run(
            ["journalctl", "--user", "-u", "kimi-playground.service", "--since", since_text, "--no-pager"],
            capture_output=True, text=True, timeout=10
        )
        log_text = result.stdout
        for pattern in LOG_PATTERNS:
            if re.search(pattern, log_text):
                return True, pattern
        return False, None
    except Exception as e:
        print(f"Log check failed: {e}", file=sys.stderr)
        return False, None

def restart_browser():
    """Restart the nv-playground-browser service."""
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} Restarting nv-playground-browser.service...", flush=True)
    try:
        subprocess.run(["systemctl", "--user", "restart", "nv-playground-browser.service"],
                       check=True, timeout=90)
        time.sleep(5)  # nv-browser-harden.service start-post restores cookies; don't restart again immediately
        print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} Browser restart complete", flush=True)
        return True
    except Exception as e:
        print(f"Browser restart failed: {e}", file=sys.stderr, flush=True)
        return False

def main():
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} Kimi Bridge Watchdog started")
    consecutive_failures = 0
    last_restart = 0.0
    restart_cooldown = 300.0
    last_checked = time.time() - 1

    while True:
        try:
            found, pattern = check_logs(last_checked)
            last_checked = time.time()
            if found:
                print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} Detected new error pattern: {pattern}", flush=True)
                consecutive_failures += 1

                now = time.time()
                # Restart only on real 422/529 events, and never while already cooling down.
                if now - last_restart > restart_cooldown:
                    last_restart = now  # reserve cooldown even if restart command times out
                    if restart_browser():
                        consecutive_failures = 0
            else:
                consecutive_failures = 0

        except Exception as e:
            print(f"Watchdog error: {e}", file=sys.stderr, flush=True)

        time.sleep(30)  # Check every 30 seconds for new events only


if __name__ == "__main__":
    main()
