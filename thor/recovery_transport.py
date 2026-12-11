"""Retry the Thor RAM sender only if it could not acquire the fastboot interface."""
import subprocess
import time


def boot_recovery(sender, checked, sleep=time.sleep):
    for delay in (0, 1, 3, 8):
        if delay:
            sleep(delay)
        try:
            return checked([str(sender), "--boot"], 120)
        except subprocess.CalledProcessError as error:
            # In this sender the bare diagnostic is emitted before even getvar.
            # Any protocol or data-phase output makes the outcome ambiguous.
            if (delay == 8 or error.returncode != 1 or
                    error.output != "target fastboot interface unavailable"):
                raise
