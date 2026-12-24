"""Loopback-only experimental SDK adapter for real application acceptance."""

import argparse
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
import select
import socket
import threading

from inference_backends.litert_protocol import State, stream, budget_request
from inference_backends.litert_requests import decode, chat


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass

    def authorized(self):
        host = self.headers.get('Host')
        allowed = {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}
        return host in allowed and self.headers.get('Origin') in (None, 'http://'+host)

    def reply(self,value,status=200):
        data=json.dumps(value).encode();self.send_response(status)
        self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)))
        self.end_headers();self.wfile.write(data)

    def do_GET(self):
        if not self.authorized():self.reply({'error':'Loopback origin required'},403);return
        if self.path=='/health':self.reply({'status':'ok'})
        elif self.path=='/slots':self.reply(self.server.state.slots())
        else:self.reply({'error':'Unknown endpoint'},404)

    def do_POST(self):
        if not self.authorized():self.reply({'error':'Loopback origin required'},403);return
        if self.path not in ('/v1/chat/completions','/apply-template','/tokenize'):
            self.reply({'error':'Unknown endpoint'},404);return
        try:
            self.connection.settimeout(30)
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=20*1024**2:raise ValueError('Invalid request size')
            payload=decode(self.rfile.read(length))
            if self.path!='/v1/chat/completions':
                self.reply(budget_request(self.server.lm,self.server.engine,self.server.state,self.path,payload))
                return
            chat(payload)
        except (ValueError,TypeError) as error:self.reply({'error':str(error)},400);return
        except RuntimeError as error:self.reply({'error':str(error)},503);return
        cancelled=threading.Event();finished=threading.Event();active={}
        def watch():
            while not finished.wait(.05):
                try:
                    readable,_,_=select.select([self.connection],[],[],0)
                    if readable and not self.connection.recv(1,socket.MSG_PEEK):
                        cancelled.set()
                        conversation=active.get('conversation')
                        if conversation is not None:conversation.cancel_process()
                        return
                except (OSError,ValueError):return
        watcher=threading.Thread(target=watch,daemon=True);watcher.start()
        streaming=payload.get('stream',False)
        try:
            if streaming:
                self.send_response(200);self.send_header('Content-Type','text/event-stream')
                self.send_header('Connection','close');self.end_headers();self.close_connection=True
            message={'role':'assistant','content':''};finish=None
            for event in stream(self.server.lm,self.server.engine,payload,self.server.state,cancelled,active):
                if streaming:
                    self.wfile.write(b'data: '+json.dumps(event).encode()+b'\n\n');self.wfile.flush()
                else:
                    delta=event['choices'][0]['delta'];message['content']+=delta.get('content','')
                    if delta.get('reasoning_content'):
                        message['reasoning_content']=message.get('reasoning_content','')+delta['reasoning_content']
                    if delta.get('tool_calls'):
                        message.setdefault('tool_calls',[]).extend({key:value for key,value in call.items() if key!='index'}
                                                                for call in delta['tool_calls'])
                    finish=event['choices'][0]['finish_reason'] or finish
            if streaming:self.wfile.write(b'data: [DONE]\n\n');self.wfile.flush()
            else:self.reply({'choices':[{'index':0,'message':message,'finish_reason':finish}]})
        except (InterruptedError,BrokenPipeError,ConnectionResetError):cancelled.set()
        except Exception as error:
            if not streaming:self.reply({'error':str(error)},500)
            else:
                try:self.wfile.write(b'data: '+json.dumps({'error':str(error)}).encode()+b'\n\n');self.wfile.flush()
                except OSError:pass
        finally:
            finished.set();watcher.join(timeout=1)


def engine_options(args, lm):
    return {'backend': lm.Backend.GPU(), 'max_num_tokens': args.context,
            'vision_backend': lm.Backend.GPU() if args.mmproj else None,
            'enable_benchmark': True,
            'enable_speculative_decoding': True,
            'use_ringbuffers_local_attention': True if args.ringbuffers_local_attention else None}


def main() -> None:
    import litert_lm as lm
    import hashlib
    def sha256(path):
        with path.open("rb") as source:
            return hashlib.file_digest(source,"sha256").hexdigest()
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',type=Path,required=True)
    parser.add_argument('--port',type=int,required=True)
    parser.add_argument('--context',type=int,default=16384)
    parser.add_argument('--ringbuffers-local-attention',action='store_true',
                        help='Experimental lower-memory cache for supported local-attention models')
    parser.add_argument('--mmproj',type=Path,help='Bundled vision mode marker for the existing app lifecycle')
    parser.add_argument('--metrics',action='store_true');parser.add_argument('--slots',action='store_true')
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    provenance=json.loads((root/'benchmarks/litert-provenance.json').read_text())
    pinned=next(row for row in provenance['larger_models'] if row['file']==args.model.name)
    if sha256(args.model)!=pinned['sha256']:raise ValueError('Pinned SDK model checksum mismatch')
    cache=root/'.native-runtime/litert-qualification/http-cache';cache.mkdir(parents=True,exist_ok=True)
    with lm.Engine(str(args.model),cache_dir=str(cache),**engine_options(args,lm)) as engine:
        server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
        server.daemon_threads=True;server.engine=engine;server.lm=lm;server.state=State()
        try:server.serve_forever()
        finally:server.server_close()


if __name__=='__main__':main()
