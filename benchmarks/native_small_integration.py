"""Real native small browser/CLI, model guards and English control checks."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

from benchmarks.checker_comparison import signature
from benchmarks.checker_scenario_score import score
from benchmarks.legacy_small_integration import ROOT, run as integration
from voice.build_native_checker import MODEL, SMALL_EXECUTABLE, SMALL_MODEL
from voice.small_transcription import NativeSmall
from voice.transcription import wake_text


def run() -> dict:
    report=dict(status='running',short_controls=[],
        limits='Real native recognizers and Flask/CLI replay; only microphone input/duplicate wrapper creation substituted. Synthetic English saved voices, no independent hearing or hardware microphone. No model downloads. Functional guard tests are not latency samples.')
    target=ROOT/'benchmarks/native-small-integration.json'
    try:
        report['dictation']=integration('cpp')
        with tempfile.TemporaryDirectory(prefix='gemma-small-functional-') as name:
            folder=Path(name);wake=folder/'wake.wav'
            subprocess.run(['ffmpeg','-nostdin','-v','error','-i',str(ROOT/'web/data/asr-tests/kokoro-full-reference.wav'),
                '-t','7','-ar','16000','-ac','1',str(wake)],check=True,timeout=30)
            report['wake']=integration('cpp',wake=True,audio=wake)
            assert report['wake']['cli']['wake_prefix_accepted']
            assert all(row['wake_prefix_accepted'] for row in report['wake']['browser'])
            assert all(row['engine']=='whisper.cpp-small' for key in ('wake','dictation') for row in report[key]['browser'])
            pcm=folder/'invalid.f32'
            for data in (b'bad',b'',bytes.fromhex('0000c07f')):
                pcm.write_bytes(data)
                result=subprocess.run([str(SMALL_EXECUTABLE),str(SMALL_MODEL),str(pcm),'auto','wake'],capture_output=True,timeout=30)
                assert result.returncode!=0
            import array
            pcm.write_bytes(array.array('f',[.01]*1600).tobytes())
            result=subprocess.run([str(SMALL_EXECUTABLE),str(MODEL),str(pcm),'auto','wake'],capture_output=True,timeout=30)
            assert result.returncode!=0 and b'Incorrect multilingual model' in result.stderr
            report['guards']=dict(invalid_empty_nan_pcm_rejected=True,base_weights_rejected=True)
        for case in json.loads((ROOT/'benchmarks/checker-scenarios.json').read_text()):
            result=NativeSmall().transcribe(ROOT/'.native-runtime/checker-scenarios'/(case['id']+'.wav'),initial_prompt='Hey Gemma. Bye Gemma.')
            checked=score(case,result['text'])
            report['short_controls'].append(dict(case=case['id'],score=checked,wake_nonempty=bool(wake_text(result))))
            assert checked['selected_tokens_preserved'] and wake_text(result),case['id']
        from voice.native_checker import transcribe_file
        base=transcribe_file(ROOT/'.native-runtime/checker-scenarios/name_nora.wav')
        old=json.loads((ROOT/'benchmarks/checker-scenarios-results.json').read_text())
        previous=next(row['engines']['cpp'] for row in old['runs'] if row['case']=='name_nora')
        assert signature(base['text'])==signature(previous['text']) and base['reliable']==previous['reliable']
        report['base_checker_unchanged']=True
        from web.app import app
        with patch.dict(os.environ,{'GEMMA_STT_BACKEND':'whisper','GEMMA_WHISPER_SMALL_BACKEND':'cpp'}):
            status=app.test_client().get('/api/speech/status').json
        assert status['native_ready'] and not status['model_loaded']
        report['status_route']=status
        report['inference_frameworks_imported']=sorted({'torch','whisper','mlx'}&set(sys.modules))
        assert not report['inference_frameworks_imported']
        report['status']='complete'
    except BaseException as exc:
        report.update(status='failed',error=repr(exc));raise
    finally: target.write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__': print(json.dumps(run(),indent=2))
