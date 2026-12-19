"""Synthetic DOCX streaming and image decoding comparisons; no model calls."""

import argparse
import hashlib
import json
from pathlib import Path
import resource
import statistics
import subprocess
import sys
import tempfile
import time
import tracemalloc
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

import pymupdf
from attachments import MAX_CHARS, read_attachment, read_image_attachment
from docx_text import read_docx

ROOT=Path(__file__).resolve().parents[1]
OUTPUT=ROOT/'benchmarks/document-images-results.json'
NS='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def legacy_docx(path: Path, limit=MAX_CHARS) -> str:
    with ZipFile(path) as archive:
        tree=ET.fromstring(archive.read('word/document.xml'))
    content='\n'.join(''.join(n.text or '' for n in p.iter(NS+'t')) for p in tree.findall('.//'+NS+'p')).strip()
    if not content: raise ValueError('No readable text found in this file')
    if limit is not None and len(content)>limit:
        return content[:limit]+f'\n[Document truncated at {limit:,} characters]'
    return content


def direct_image(path: Path) -> bytes:
    image=pymupdf.Pixmap(path)
    scale=min(1,1600/max(image.width,image.height))
    if scale<1: image=pymupdf.Pixmap(image,image.width*scale,image.height*scale)
    if image.alpha: image=pymupdf.Pixmap(image,0)
    return image.tobytes('png')


def measure(mode: str, path: Path) -> dict:
    action={'docx_old':lambda:legacy_docx(path),'docx_stream':lambda:read_docx(path,MAX_CHARS), 'docx_hybrid':lambda:read_attachment(str(path)),
        'image_old':lambda:read_image_attachment(str(path)),'image_direct':lambda:direct_image(path)}[mode]
    rows=[]
    for _ in range(5):
        began=time.perf_counter();value=action();rows.append((time.perf_counter()-began)*1000)
    rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024**2
    output=dict(mode=mode,median_ms=statistics.median(rows),process_peak_rss_mib=rss)
    if isinstance(value,str): value=value.encode()
    output['output_sha256']=hashlib.sha256(value).hexdigest()
    if mode.startswith('image'):
        pix=pymupdf.Pixmap(value)
        output.update(pixels_sha256=hashlib.sha256(pix.samples).hexdigest(),
            dimensions=[pix.width,pix.height,pix.n])
        del pix
    del value
    tracemalloc.start();value=action();_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
    output['traced_peak_bytes']=peak
    return output


def fixtures(folder: Path) -> list[tuple[str,Path,tuple[str,...]]]:
    cases=[]
    for name,count in (('small',20),('large',12000)):
        path=folder/(name+'.docx')
        with ZipFile(path,'w',compression=ZIP_DEFLATED) as archive, archive.open('word/document.xml','w') as stream:
            stream.write(b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>')
            for index in range(count):
                text=f'Paragraph {index}: caf\u00e9 amount 17.50, do not delete. '
                stream.write(('<w:p>'+('<w:r><w:t>'+text+'</w:t></w:r>')*8+'</w:p>').encode())
            stream.write(b'</w:body></w:document>')
        cases.append(('docx_'+name,path,('docx_old','docx_stream','docx_hybrid')))
    for name,width,height,alpha,dpi in [('small',512,384,False,72),('large',3200,2100,False,72),
            ('transparent',512,384,True,72),('dpi144',512,384,False,144)]:
        path=folder/(name+'.png')
        with pymupdf.open() as document:
            page=document.new_page(width=width,height=height)
            page.draw_rect(pymupdf.Rect(10,10,width*.66,height*.7),fill=(.2,.4,.6),color=(1,0,0))
            page.insert_text((20,30),'Preserve 17.50 and negation')
            pix=page.get_pixmap(alpha=alpha);pix.set_dpi(dpi,dpi);pix.save(path);del pix
        cases.append(('image_'+name,path,('image_old','image_direct')))
    return cases


def run() -> None:
    report=dict(python=sys.version, pymupdf=pymupdf.VersionBind, max_chars=MAX_CHARS, runs=[],inputs=[],limits='Synthetic cached files, three fresh processes per option/fixture, five timing calls before separate tracemalloc. Process RSS includes imports/native allocations, not whole-app physical memory. Traced allocation excludes native MuPDF. No inference/uploads/user files. Image alternative must preserve dimensions/pixels, not merely decode faster.')
    with tempfile.TemporaryDirectory(prefix='gemma-doc-images-') as name:
        for case,path,modes in fixtures(Path(name)):
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
            report['inputs'].append(dict(case=case,bytes=path.stat().st_size,sha256=digest))
            for trial in range(3):
                for mode in modes if trial%2==0 else modes[::-1]:
                    result=subprocess.run([sys.executable,'-m','benchmarks.document_images',
                        '--mode',mode,'--path',str(path)],capture_output=True,text=True,check=True,timeout=120)
                    row=json.loads(result.stdout);row.update(case=case,trial=trial)
                    report['runs'].append(row)
                    OUTPUT.write_text(json.dumps(report,indent=2)+'\n')
            assert hashlib.sha256(path.read_bytes()).hexdigest()==digest
    report['summary']={}
    for case in sorted({r['case'] for r in report['runs']}):
        report['summary'][case]={}
        for mode in sorted({r['mode'] for r in report['runs'] if r['case']==case}):
            rows=[r for r in report['runs'] if r['case']==case and r['mode']==mode]
            report['summary'][case][mode]={key:statistics.median(r[key] for r in rows)
                for key in ('median_ms','process_peak_rss_mib','traced_peak_bytes')}
        rows=[r for r in report['runs'] if r['case']==case]
        report['summary'][case]['exact_output_equal']=len({r['output_sha256'] for r in rows})==1
        if case.startswith('image'):
            report['summary'][case]['exact_pixels_equal']=len({r['pixels_sha256'] for r in rows})==1 and len({tuple(r['dimensions']) for r in rows})==1
    OUTPUT.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report['summary'],indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=('docx_old','docx_stream','docx_hybrid','image_old','image_direct'))
    parser.add_argument('--path',type=Path)
    args=parser.parse_args()
    if args.mode: print(json.dumps(measure(args.mode,args.path)))
    else: run()
