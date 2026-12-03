import time

# Captured before the (heavy) imports below, so startup timing can measure how long
# loading the program's modules — chiefly the device library — actually takes.
_PROCESS_START = time.monotonic()

from iactivator import webui

if __name__ == "__main__":
    webui.PROCESS_START = _PROCESS_START
    webui.main()
