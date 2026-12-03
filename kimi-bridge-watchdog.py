#!/usr/bin/env python3
"""Watchdog for Kimi Bridge - restarts browser ONLY on actual browser failures.

422/529 from NVIDIA upstream are NOT browser failures — they are API rejections
that the bridge handles with retries and fresh captcha tokens. Restarting the
browser on 422 breaks the CDP connection and causes "Connection to remote host
was lost" for in-flight requests.

Only restart on genuine browser/playground failures:
- "playground page did not load hCaptcha" — page/captcha context is broken
- CDP/WebSocket connection errors — browser crashed or CDP port died
"""
import re
import subprocess
import sys
import time

# Patterns that indicate the BROWSER/PLAYGROUND is broken, not NVIDIA's API.
BROWSER_FAILURE_PATTERNS = [
    r"playground page did not load hCaptcha",
    r"WebSocketConnectionClosedException",
    r"Connection to remote host was lost",
    r"cdp.*no reply",
    r"cdp.*Connection refused",
    r"hCaptcha mint failed",
    r"Page\.navigate.*timeout",
]

def check_logs(since):
    """Check only new logs for browser failure patterns."""
    try:
        since_text = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(since))
        result = subprocess.run(
            ["journalctl", "--user", "-u", "kimi-playground.service", "--since", since_text, "--no-pager"],
            capture_output=True, text=True, timeout=10
        )
        log_text = result.stdout
        for pattern in BROWSER_FAILURE_PATTERNS:
            if re.search(pattern, log_text, re.IGNORECASE):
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
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} Kimi Bridge Watchdog started (browser-failure only)")
    last_restart = 0.0
    restart_cooldown = 60.0
    last_checked = time.time() - 1

    while True:
        try:
            found, pattern = check_logs(last_checked)
            last_checked = time.time()
            if found:
                print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} Detected browser failure pattern: {pattern}", flush=True)

                now = time.time()
                if now - last_restart > restart_cooldown:
                    last_restart = now
                    if restart_browser():
                        print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} Browser restarted due to {pattern}", flush=True)

        except Exception as e:
            print(f"Watchdog error: {e}", file=sys.stderr, flush=True)

        time.sleep(10)


if __name__ == "__main__":
    main()
