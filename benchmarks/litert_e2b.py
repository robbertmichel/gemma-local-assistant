"""Isolated E2B speed/physical-footprint comparison; production is untouched."""

import argparse
import ctypes
import dataclasses
import json
import os
from pathlib import Path
import struct
import threading
import time

import psutil

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / '.native-runtime/litert-test'
CASES = {
    'amount': 'An invoice is 120 euros before a 20 percent discount. Reply with only the final amount in euros.',
    'negation': 'Summarize in one sentence: Keep invoice A. Do not delete it. Delete only invoice B.',
    'json': 'Return only JSON with keys name and quantity for this request: add three apples to my shopping list.',
    'document': ('Reference notes: The launch is Thursday. Support signs off. The budget is 240 euros. '
                 + 'Background: teams review their ordinary weekly progress. ' * 160
                 + '\nReturn only JSON with launch, approver, and budget_euros from the reference notes.'),
    'generation': 'Explain in about 100 words how to organise a small project, including planning, implementation and verification.',
}


class Memory:
    """Sample target process footprint/RSS and host swap; excludes external ANE services."""
    def __init__(self, pid=None):
        self.pid = pid or os.getpid()
        self.lib = ctypes.CDLL('/usr/lib/libproc.dylib')
        self.peak = 0
        self.rss = 0
        self.stop = threading.Event()
        self.swap_before = psutil.swap_memory().used
        self.swap_peak = self.swap_before
        self.host_before = psutil.virtual_memory()._asdict()
        self.host_peak_used = self.host_before['used']
        self.host_min_available = self.host_before['available']
        self.thread = threading.Thread(target=self.sample, daemon=True)
        self.thread.start()

    def sample(self):
        while not self.stop.is_set():
            data = ctypes.create_string_buffer(96)
            if self.lib.proc_pid_rusage(self.pid, 0, data) == 0:
                self.peak = max(self.peak, struct.unpack_from('Q', data, 72)[0])
                self.rss = max(self.rss, struct.unpack_from('Q', data, 64)[0])
            self.swap_peak = max(self.swap_peak, psutil.swap_memory().used)
            host = psutil.virtual_memory()
            self.host_peak_used = max(self.host_peak_used, host.used)
            self.host_min_available = min(self.host_min_available, host.available)
            self.stop.wait(.05)

    def finish(self):
        self.stop.set()
        self.thread.join()
        return dict(peak_physical_bytes=self.peak, peak_rss_bytes=self.rss,
                    host_swap_before=self.swap_before, host_swap_peak=self.swap_peak,
                    host_swap_after=psutil.swap_memory().used,
                    whole_host_before=self.host_before,
                    whole_host_peak_used=self.host_peak_used,
                    whole_host_min_available=self.host_min_available,
                    whole_host_after=psutil.virtual_memory()._asdict())


def litert(mtp, output, model=None, backend='npu', context=8192, int8_kv=False, iterations=4):
    import litert_lm as lm
    memory = Memory()
    started = time.monotonic()
    model=model or STORE/'gemma-4-E2B-it_coreai_4k_32k.litertlm'
    result = dict(backend='litert-'+backend, model=str(model), mtp=mtp, context=context, max_output=160, runs=[])
    result.update(status='starting', int8_kv=int8_kv)
    output.write_text(json.dumps(result, indent=2)+'\n')
    try:
        (STORE/'cache').mkdir(exist_ok=True)
        with lm.Engine(str(model),
                       backend=getattr(lm.Backend,backend.upper())(), max_num_tokens=context,
                       vision_backend=lm.Backend.GPU(),
                       audio_backend=None if '26B' in model.name else lm.Backend.CPU(),
                       cache_dir=str(STORE/'cache'), enable_benchmark=True,
                       kv_cache_type=lm.KvCacheType.INT8 if int8_kv else None,
                       enable_speculative_decoding=mtp) as engine:
            result['load_s'] = time.monotonic()-started
            result['status']='running'
            output.write_text(json.dumps(result, indent=2)+'\n')
            print('ANE loaded', result['load_s'], flush=True)
            for iteration in range(iterations):
                for name, prompt in CASES.items():
                    request_start=time.monotonic()
                    with engine.create_conversation(
                        system_message='Follow the user instructions precisely. Answer in English.',
                        sampler_config=lm.SamplerConfig(temperature=0, top_k=1, seed=42),
                        thinking_config=lm.ThinkingConfig(enable_thinking=False),
                        max_output_tokens=160, enable_speculative_decoding=mtp,
                    ) as conversation:
                        begin=time.monotonic(); first=None; chunks=[]
                        for chunk in conversation.send_message_stream(prompt):
                            text=str(chunk)
                            if text and first is None: first=time.monotonic()-begin
                            chunks.append(text)
                        row=dict(case=name, iteration=iteration, wall_s=time.monotonic()-begin,
                                 end_to_end_s=time.monotonic()-request_start,
                                 setup_s=begin-request_start,
                                 ttft_s=first, answer=''.join(chunks),
                                 native=dataclasses.asdict(conversation.get_benchmark_info()))
                        result['runs'].append(row)
                        output.write_text(json.dumps(result, indent=2)+'\n')
                        print(name, iteration, row['wall_s'], flush=True)
            with engine.create_conversation(max_output_tokens=512,
                    thinking_config=lm.ThinkingConfig(enable_thinking=False)) as conversation:
                cancelled_at=None
                for chunk in conversation.send_message_stream('Count from 1 to 500, one number per line.'):
                    if str(chunk) and cancelled_at is None:
                        cancelled_at=time.monotonic()
                        conversation.cancel_process()
                result['cancel_s']=None if cancelled_at is None else time.monotonic()-cancelled_at
            with engine.create_conversation(max_output_tokens=16,
                    thinking_config=lm.ThinkingConfig(enable_thinking=False)) as conversation:
                result['after_cancel_answer']=str(conversation.send_message('Reply with OK only.'))
    except Exception as error:
        result['error']=repr(error)
    finally:
        result['memory']=memory.finish()
        result['total_s']=time.monotonic()-started
        result['status']='error' if 'error' in result else 'complete'
        output.write_text(json.dumps(result, indent=2)+'\n')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mtp', action='store_true')
    parser.add_argument('--model', type=Path)
    parser.add_argument('--backend', choices=['npu','gpu'], default='npu')
    parser.add_argument('--context', type=int, default=8192)
    parser.add_argument('--int8-kv', action='store_true')
    parser.add_argument('--iterations', type=int, default=4)
    parser.add_argument('--output', type=Path, required=True)
    args=parser.parse_args()
    litert(args.mtp, args.output, args.model, args.backend, args.context, args.int8_kv, args.iterations)
