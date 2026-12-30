"""Read the standard PiPower5 input device for OLED controls.

The unified driver reports the MCU button as a normal Linux input device
named "SunFounder PiPower5 Power Button".  This listener does not grab the
device: systemd-logind keeps handling KEY_POWER while pm_auto wakes the OLED.
"""

import glob
import os
import select
import threading
import time


DEVICE_NAME = "SunFounder PiPower5 Power Button"


class PiPower5InputListener:
    def __init__(self, callback, log=None, name=DEVICE_NAME):
        self.callback = callback
        self.log = log
        self.name = name
        self._stop = threading.Event()
        self._thread = None

    def find_event_path(self):
        for name_path in glob.glob('/sys/class/input/input*/name'):
            try:
                with open(name_path, 'r', encoding='utf-8') as handle:
                    if handle.read().strip() != self.name:
                        continue
            except OSError:
                continue
            event = os.path.basename(os.path.dirname(name_path)).replace('input', 'event')
            return '/dev/input/' + event
        return None

    def _run(self):
        try:
            from evdev import InputDevice, ecodes
        except ImportError as e:
            if self.log:
                self.log.warning(f'PiPower5 input listener unavailable: {e}')
            return
        device = None
        while not self._stop.is_set():
            if device is None:
                path = self.find_event_path()
                if not path or not os.path.exists(path):
                    time.sleep(1)
                    continue
                try:
                    device = InputDevice(path)
                except OSError as e:
                    if self.log:
                        self.log.debug(f'PiPower5 input {path} open failed: {e}')
                    time.sleep(1)
                    continue
                try:
                    device.grab()
                except OSError as e:
                    if self.log:
                        self.log.warning(f'PiPower5 input grab failed, continuing ungrabbed: {e}')
                if self.log:
                    self.log.info(f'PiPower5 input listener on {path}')
            try:
                ready, _, _ = select.select([device.fd], [], [], 0.5)
                if not ready:
                    continue
                last_scan = 0
                for event in device.read():
                    if event.type == ecodes.EV_MSC and event.code == ecodes.MSC_SCAN:
                        last_scan = event.value
                    elif (event.type == ecodes.EV_KEY and
                            event.code == ecodes.KEY_POWER and event.value == 1):
                        try:
                            self.callback(last_scan or 1)
                        except Exception as e:
                            if self.log:
                                self.log.debug(f'PiPower5 button callback failed: {e}')
                        last_scan = 0
            except OSError as e:
                if self.log:
                    self.log.debug(f'PiPower5 input device lost: {e}')
                try:
                    device.close()
                except OSError:
                    pass
                device = None
                if not self._stop.is_set():
                    time.sleep(1)
        if device is not None:
            try:
                device.close()
            except OSError:
                pass

    def start(self):
        self._thread = threading.Thread(target=self._run, name='pipower5-input', daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.5)
            self._thread = None
