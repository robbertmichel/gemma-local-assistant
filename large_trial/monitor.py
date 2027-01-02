"""Whole-host counters are separate from worker footprints and GPU allocation."""
import threading


class HostMonitor:
    def __init__(self):
        self.finished=threading.Event();self.minimum_available=None;self.swap_start=None
        self.swap_peak=None;self.failure=None;self.samples=0
        self.peak_used=None

    def sample(self):
        import psutil
        memory=psutil.virtual_memory();available=memory.available;used=memory.used
        swap=psutil.swap_memory().used
        if any(type(n) is not int or n<0 for n in (available,used,swap)):
            raise ValueError('Missing host memory counters')
        self.minimum_available=available if self.minimum_available is None else min(available,self.minimum_available)
        self.swap_start=swap if self.swap_start is None else self.swap_start
        self.swap_peak=swap if self.swap_peak is None else max(swap,self.swap_peak)
        self.samples+=1
        self.peak_used=used if self.peak_used is None else max(used,self.peak_used)

    def observe(self):
        while not self.finished.wait(.1):
            try:self.sample()
            except Exception as error:
                self.failure=type(error).__name__;return

    def __enter__(self):
        self.sample();self.thread=threading.Thread(target=self.observe,daemon=True)
        self.thread.start();return self

    def __exit__(self,*_):
        self.finished.set();self.thread.join(2)
        try:self.sample()
        except Exception as error:self.failure=type(error).__name__

    def summary(self):
        if self.failure or not self.samples:raise RuntimeError('Host observer failed')
        return dict(minimum_host_available_bytes=self.minimum_available,
                    peak_host_used_bytes=self.peak_used,
                    host_swap_growth_bytes=max(0,self.swap_peak-self.swap_start))
