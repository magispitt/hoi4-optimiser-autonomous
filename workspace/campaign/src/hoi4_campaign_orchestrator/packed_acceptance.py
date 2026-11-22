"""Lossless text-safe storage of large acceptance evidence inside file 16.

The semantic identity is the SHA-256 of the uncompressed bytes. Compression is
storage only, never state equivalence or search pruning.
"""
import base64,json,zlib
from hashlib import sha256
from pathlib import Path


def write_packed(source,destination):
    raw=Path(source).read_bytes()
    envelope=dict(schema=1,encoding='zlib-base64',bytes=len(raw),sha256=sha256(raw).hexdigest(),
        data=base64.b64encode(zlib.compress(raw,9)).decode('ascii'))
    Path(destination).write_text(json.dumps(envelope,sort_keys=True,separators=(',',':'))+'\n',encoding='utf-8',newline='\n')
    assert read_packed(destination)==raw
    return {k:v for k,v in envelope.items() if k!='data'}


def read_packed(path):
    obj=json.loads(Path(path).read_text(encoding='utf-8'))
    if set(obj)!={'schema','encoding','bytes','sha256','data'} or obj['schema']!=1 or obj['encoding']!='zlib-base64':
        raise ValueError('unknown packed acceptance format')
    if type(obj['bytes']) is not int or not 0<=obj['bytes']<=512*1024*1024:
        raise ValueError('packed acceptance size outside supported bound')
    compressed=base64.b64decode(obj['data'],validate=True);decoder=zlib.decompressobj()
    raw=decoder.decompress(compressed,obj['bytes']+1)
    if len(raw)!=obj['bytes'] or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail or sha256(raw).hexdigest()!=obj['sha256']:
        raise ValueError('packed acceptance byte/hash mismatch')
    return raw


def read_packed_json(path):return json.loads(read_packed(path))
