from pm_auto.libs.addon import Addon
from pm_auto.libs.utils import log_error
from pm_auto.libs.task_scheduler import TaskScheduler

from sf_rpi_status import \
    get_cpu_temperature, \
    get_gpu_temperature, \
    get_cpu_percent, \
    get_cpu_freq, \
    get_cpu_count, \
    get_memory_info, \
    get_disks, \
    get_disk_info, \
    get_disks_info, \
    get_boot_time, \
    get_ips, \
    get_macs, \
    get_network_connection_type, \
    get_network_speed

import time
import asyncio

from .system_diagnostics import collect_system_diagnostics
from .storage_diagnostics import collect_storage_diagnostics

class SystemAddon(Addon):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.event.subscribe('shutdown', self._on_shutdown)
        self.event.subscribe('request_ips', self._on_request_ips)
        self.tasks = TaskScheduler()
        self._is_ready = True

        # A list of last disk keys, for knowing which disk is gone,
        # and need to be removed from data
        self.disk_keys = []
        self.diagnostic_keys = set()
        self.storage_diagnostic_keys = set()

    @log_error
    def fetch_ip_data(self):
        ips = get_ips()
        result = {'ips': ips}
        for name in ips:
            result[f'ip_{name}'] = ips[name]
        macs = get_macs()
        for name in macs:
            result[f'mac_{name}'] = macs[name]
        result['network_type'] = '&'.join(get_network_connection_type())
        return result

    @log_error
    def _on_request_ips(self, *args):
        data = self.fetch_ip_data()
        self.event.publish('ip_data', data)

    @log_error
    def _on_shutdown(self, *args):
        if len(args) == 0:
            reason = 'None'
        else:
            reason = args[0]
        if reason != 'None' or reason != None or reason != 0:
            self.log.info(f"Shutdown reason: {reason}")
            self.event.publish('before_shutdown', reason)
            time.sleep(2)

            try:
                from sf_rpi_status import shutdown
                shutdown()
            except Exception as e:
                self.log.error(f"Failed to shutdown: {e}")
                from os import system
                system("shutdown -h now")

    @log_error
    def task_once(self):
        data = {}
        data['cpu_count'] = int(get_cpu_count())
        self.event.publish('data_changed', data)

    @log_error
    def task_1s(self):
        data = {}
        data['boot_time'] = float(get_boot_time())

        data['cpu_temperature'] = float(get_cpu_temperature()) if get_cpu_temperature() is not None else None
        data['gpu_temperature'] = float(get_gpu_temperature()) if get_gpu_temperature() is not None else None
        cpu_percent = get_cpu_percent()
        data['cpu_percent'] = float(cpu_percent)
        cpu_percents = get_cpu_percent(percpu=True)
        for i, percent in enumerate(cpu_percents):
            data[f'cpu_{i}_percent'] = float(percent)

        cpu_freq = get_cpu_freq()
        data['cpu_freq'] = float(cpu_freq.current)
        data['cpu_freq_min'] = float(cpu_freq.min)
        data['cpu_freq_max'] = float(cpu_freq.max)

        memory = get_memory_info()
        data['memory_total'] = int(memory.total)
        data['memory_available'] = int(memory.available)
        data['memory_percent'] = float(memory.percent)
        data['memory_used'] = int(memory.used)
    
        network_speed = get_network_speed()
        data['network_upload_speed'] = int(network_speed.upload)
        data['network_download_speed'] = int(network_speed.download)
    
        self.event.publish('data_changed', data)

    @log_error
    def task_diagnostics(self):
        data = collect_system_diagnostics(self.log)

        keys = set(data)
        delete_keys = list(self.diagnostic_keys - keys)

        self.event.publish(
            'data_changed',
            data,
            delete_keys=delete_keys,
        )
        self.diagnostic_keys = keys

    async def task_storage_diagnostics(self):
        # SMART subprocesses must not block the event loop.
        loop = asyncio.get_running_loop()

        data = await loop.run_in_executor(
            None,
            collect_storage_diagnostics,
            self.log,
        )

        if not self.running:
            return

        keys = set(data)
        delete_keys = sorted(
            self.storage_diagnostic_keys - keys
        )

        self.event.publish(
            'data_changed',
            data,
            delete_keys=delete_keys,
        )

        self.storage_diagnostic_keys = keys

    @log_error
    def task_3s(self):
        data = {}
        self.event.publish('data_changed', data)

    @log_error
    def task_5s(self):
        data = {}
        data['disk_list'] = get_disks()
        disks = get_disks_info(temperature=True)
        data['disks'] = disks
        for disk_name in disks:
            disk = disks[disk_name]
            data[f'disk_{disk_name}_mounted'] = int(disk.mounted)
            data[f'disk_{disk_name}_total'] = int(disk.total)
            data[f'disk_{disk_name}_used'] = int(disk.used)
            data[f'disk_{disk_name}_free'] = int(disk.free)
            data[f'disk_{disk_name}_percent'] = float(disk.percent)
            if (disk.temperature is not None):
                data[f'disk_{disk_name}_temperature'] = float(disk.temperature)
                
        # Get current disk keys
        keys = list(data.keys())
        # Find disk keys that is gone
        delete_keys = []
        for key in self.disk_keys:
            if key not in keys:
                delete_keys.append(key)
        # Update disk keys
        self.disk_keys = keys
        
        self.event.publish('data_changed', data, delete_keys=delete_keys)

    @log_error
    async def _main(self):
        self.log.debug("SystemAddon main loop started")
        await self.tasks.run_once(self.task_once, 1)
        await self.tasks.run_periodically(self.task_1s, 1)
        await self.tasks.run_periodically(self.task_5s, 5)
        await self.tasks.run_periodically(self.task_diagnostics, 5)
        await self.tasks.run_periodically(
            self.task_storage_diagnostics, 120
        )
        while self.running:
            await asyncio.sleep(1)

    @log_error
    async def _stop(self):
        await self.tasks.stop()
