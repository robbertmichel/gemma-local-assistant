"""Verify a BF16 GGUF export against every official source tensor before trials."""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT=Path(__file__).resolve().parents[1]


def sha256(path: Path) -> str:
    digest=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024**2),b''):digest.update(chunk)
    return digest.hexdigest()


def tokenizer_parity(reader,source: Path) -> dict:
    raw=json.loads((source/'tokenizer.json').read_text());vocab=dict(raw['model']['vocab'])
    vocab.update({item['content']:item['id'] for item in raw.get('added_tokens',[])})
    tokens=reader.get_field('tokenizer.ggml.tokens').contents()
    if len(vocab)!=len(tokens) or any(tokens[index]!=text for text,index in vocab.items()):
        raise ValueError('Tokenizer vocabulary/ID mismatch')
    config=json.loads((source/'tokenizer_config.json').read_text())
    for kind in ('bos','eos','pad'):
        text=config.get(kind+'_token')
        if isinstance(text,dict):text=text['content']
        if text:
            value=reader.get_field('tokenizer.ggml.'+('padding' if kind=='pad' else kind)+'_token_id')
            if value is None or value.contents()!=vocab[text]:raise ValueError('Tokenizer special ID mismatch '+kind)
    official=(source/'chat_template.jinja').read_text()
    exported=reader.get_field('tokenizer.chat_template').contents()
    return {'vocabulary_entries':len(vocab),'vocabulary_and_special_ids_match':True,
        'embedded_template_matches_official':exported==official,
        'requires_official_template_override':exported!=official,
        'official_template_sha256':sha256(source/'chat_template.jinja')}


def audit(source: Path,asset: Path,expected_sha: str) -> dict:
    sys.path.insert(0,str(ROOT/'.native-runtime/dory/source/gguf-py'))
    import gguf
    if sha256(asset)!=expected_sha:raise ValueError('BF16 export checksum mismatch')
    original=source/'model.safetensors'
    if sha256(original)!='207483664dfef54c4c4438863260d3ba423bf3d6009b43fe84264b281e9fda23':
        raise ValueError('Official source tensor checksum mismatch')
    config=json.loads((source/'config.json').read_text())
    with original.open('rb') as stream:
        size=struct.unpack('<Q',stream.read(8))[0];header=json.loads(stream.read(size))
    tensors={k:v for k,v in header.items() if k!='__metadata__'}
    if len(tensors)!=507 or any(v['dtype']!='BF16' for v in tensors.values()):
        raise ValueError('Expected507original BF16 tensors')
    reader=gguf.GGUFReader(str(asset));exported={t.name:t for t in reader.tensors}
    if len(exported)!=len(tensors):raise ValueError('Exported tensor coverage mismatch')
    def field(name: str):
        value=reader.get_field(name)
        if value is None:raise ValueError('Missing metadata '+name)
        return value.contents()
    expected={'general.architecture':'dory','dory.block_count':config['num_hidden_layers'],
        'dory.input_layer_count':config['n_input_layers'],
        'dory.recurrent_layer_count':config['n_recurrent_layers'],
        'dory.output_layer_count':config['n_output_layers'],
        'dory.num_loops':config['n_recurrent_loops'],
        'dory.recurrent_kv_cache_mode':config['recurrent_kv_cache_mode'],
        'dory.layer_pattern':''.join({'sliding_attention':'S','full_attention':'*','mlp':'-'}[v] for v in config['layer_types'])}
    for key,value in expected.items():
        if field(key)!=value:raise ValueError('Export metadata mismatch '+key)
    mapping=gguf.get_tensor_name_map(gguf.MODEL_ARCH.DORY,config['num_hidden_layers'])
    checked=set()
    with original.open('rb') as stream:
        for name,value in tensors.items():
            mapped=mapping.get_name(name,try_suffixes=('.weight','.bias'))
            if not mapped:raise ValueError('Unmapped source tensor '+name)
            if not mapped.endswith('.weight'):mapped+='.weight'
            tensor=exported[mapped]
            if tensor.tensor_type!=gguf.GGMLQuantizationType.BF16:
                raise ValueError('Non-BF16 exported tensor '+mapped)
            if tuple(tensor.shape[::-1])!=tuple(value['shape']):raise ValueError('Tensor shape mismatch '+mapped)
            start,end=value['data_offsets'];data=memoryview(tensor.data).cast('B')
            if len(data)!=end-start:raise ValueError('Tensor byte length mismatch '+mapped)
            stream.seek(8+size+start)
            for offset in range(0,len(data),1024**2):
                chunk=data[offset:offset+1024**2]
                if stream.read(len(chunk))!=chunk.tobytes():raise ValueError('Tensor byte mismatch '+mapped)
            checked.add(mapped)
    if checked!=set(exported):raise ValueError('Incomplete BF16 tensor coverage')
    return {'status':'passed','tensor_count':len(checked),'all_bf16':True,
        'tokenizer':tokenizer_parity(reader,source),
        'complete_byte_shape_name_parity':True,'metadata':expected,'export_sha256':expected_sha,
        'limits':'Tensor parity does not establish forward-logit, task quality, speed or device fit.'}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path);parser.add_argument('asset',type=Path)
    parser.add_argument('--sha256',required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();result=audit(args.source,args.asset,args.sha256)
    args.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
