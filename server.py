#!/usr/bin/env python3
"""Local-only motor insurance demo server. Python standard library only."""
import base64, binascii, datetime, io, json, os, re, threading, uuid, webbrowser, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from xml.sax.saxutils import escape
ROOT=Path(__file__).resolve().parent
DATA=Path(os.environ.get('AUTO_DATA_DIR',str(ROOT/'data'))).expanduser().resolve()
UPLOADS=DATA/'uploads'
SCHEMA=json.loads((ROOT/'schema.json').read_text(encoding='utf-8'))
LOCK=threading.Lock()
MAX_REQUEST=29*1024*1024
MAX_FILE=8*1024*1024
MAX_TOTAL=20*1024*1024
NAMES=list(SCHEMA)

def headers_for(kind):
    return ['Reference','Submitted at','Documents folder','Documents']+[field[0] for _,section in SCHEMA[kind] for field in section]

def safe_cell(v):
    s=str(v if v is not None else '')[:32000]
    if s.lstrip().startswith(('=','+','-','@')):s="'"+s
    return s

def col_name(n):
    out=''
    while n:
        n,r=divmod(n-1,26);out=chr(65+r)+out
    return out

def workbook_bytes():
    ns='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    sheets=[]
    for kind in NAMES:
        rows=[headers_for(kind)]
        source=DATA/(kind.lower().replace(' ','_')+'.jsonl')
        if source.exists():
            for line in source.read_text(encoding='utf-8').splitlines():
                if not line.strip():continue
                item=json.loads(line)
                rows.append([item['reference'],item['submitted_at'],item['documents_folder'],', '.join(item['documents'])]+[item['fields'].get(k,'') for k in headers_for(kind)[4:]])
        cells=[]
        for r,row in enumerate(rows,1):
            items=[]
            for c,v in enumerate(row,1):
                val=escape(safe_cell(v),{'"':'&quot;'})
                style=' s="1"' if r==1 else ''
                items.append(f'<c r="{col_name(c)}{r}" t="inlineStr"{style}><is><t xml:space="preserve">{val}</t></is></c>')
            cells.append(f'<row r="{r}">'+''.join(items)+'</row>')
        last=col_name(len(rows[0]))
        cols=''.join(f'<col min="{i}" max="{i}" width="{26 if i>4 else 22}" customWidth="1"/>' for i in range(1,len(rows[0])+1))
        sheets.append(f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="{ns}"><dimension ref="A1:{last}{len(rows)}"/><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="17"/><cols>{cols}</cols><sheetData>{"".join(cells)}</sheetData><autoFilter ref="A1:{last}{len(rows)}"/></worksheet>')
    workbook=f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="{ns}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'+''.join(f'<sheet name="{escape(n)}" sheetId="{i}" r:id="rId{i}"/>' for i,n in enumerate(NAMES,1))+'</sheets></workbook>'
    relationships='<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+''.join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1,5))+'<Relationship Id="rId5" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>'
    types='<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'+''.join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1,5))+'</Types>'
    styles=f'<?xml version="1.0" encoding="UTF-8"?><styleSheet xmlns="{ns}"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF0B477F"/><bgColor indexed="64"/></patternFill></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFill="1" applyFont="1"/></cellXfs></styleSheet>'
    output=io.BytesIO()
    with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml',types)
        z.writestr('_rels/.rels','<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr('xl/workbook.xml',workbook)
        z.writestr('xl/_rels/workbook.xml.rels',relationships)
        z.writestr('xl/styles.xml',styles)
        for i,s in enumerate(sheets,1):z.writestr(f'xl/worksheets/sheet{i}.xml',s)
    return output.getvalue()

def refresh_workbook():
    DATA.mkdir(parents=True,exist_ok=True)
    tmp=DATA/'insurance_submissions.tmp.xlsx'
    tmp.write_bytes(workbook_bytes())
    os.replace(tmp,DATA/'insurance_submissions.xlsx')

class Handler(BaseHTTPRequestHandler):
    def respond(self,code,body,ctype):
        self.send_response(code);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(body)
    def error_json(self,code,msg):self.respond(code,json.dumps({'error':msg}).encode(),'application/json')
    def do_GET(self):
        path=urlparse(self.path).path
        if path in ('/','/index.html'):
            self.respond(200,(ROOT/'index.html').read_bytes(),'text/html; charset=utf-8')
        elif path=='/api/workbook':
            with LOCK:
                refresh_workbook();body=(DATA/'insurance_submissions.xlsx').read_bytes()
            self.send_response(200);self.send_header('Content-Type','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');self.send_header('Content-Disposition','attachment; filename="insurance_submissions.xlsx"');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        else:self.error_json(404,'Not found')
    def do_POST(self):
        if urlparse(self.path).path!='/api/submit':return self.error_json(404,'Not found')
        try:
            length=int(self.headers.get('Content-Length','0'))
            if length<=0 or length>MAX_REQUEST:return self.error_json(413,'Request too large')
            request=json.loads(self.rfile.read(length))
            kind=request.get('type');fields=request.get('fields');attachments=request.get('attachments',[])
            if kind not in SCHEMA or not isinstance(fields,dict) or not isinstance(attachments,list):return self.error_json(400,'Invalid submission')
            expected={f[0]:f for _,section in SCHEMA[kind] for f in section}
            if any(k not in expected for k in fields):return self.error_json(400,'Unknown form field')
            for label,typ,_,required in expected.values():
                v=fields.get(label,'')
                if not isinstance(v,(str,bool,int,float)) or (required and not str(v).strip()):return self.error_json(400,'Missing or invalid '+label)
            decoded=[];total=0
            for att in attachments:
                if not isinstance(att,dict) or not isinstance(att.get('name'),str) or not isinstance(att.get('data'),str):return self.error_json(400,'Invalid attachment')
                raw=base64.b64decode(att['data'],validate=True)
                if len(raw)>MAX_FILE:return self.error_json(413,'A file exceeds 8 MB')
                total+=len(raw)
                if total>MAX_TOTAL:return self.error_json(413,'Attachments exceed 20 MB')
                name=Path(att['name'].replace('\\','/')).name
                name=re.sub(r'[^A-Za-z0-9._ -]','_',name).strip(' .')[:100] or 'document'
                decoded.append((name,raw))
            with LOCK:
                ref=kind.replace(' ','').upper()+'-'+datetime.datetime.now().strftime('%Y%m%d')+'-'+uuid.uuid4().hex[:8].upper()
                folder=UPLOADS/kind.replace(' ','_')/ref
                folder.mkdir(parents=True,exist_ok=False)
                filenames=[]
                for i,(name,raw) in enumerate(decoded,1):
                    filename=f'{i:02d}_{name}'
                    (folder/filename).write_bytes(raw)
                    filenames.append(filename)
                relative=str(folder.relative_to(ROOT)) if folder.is_relative_to(ROOT) else str(folder)
                record={'reference':ref,'submitted_at':datetime.datetime.now().astimezone().isoformat(timespec='seconds'),'documents_folder':relative,'documents':filenames,'fields':fields}
                DATA.mkdir(parents=True,exist_ok=True)
                with (DATA/(kind.lower().replace(' ','_')+'.jsonl')).open('a',encoding='utf-8') as f:f.write(json.dumps(record,ensure_ascii=False)+'\n')
                refresh_workbook()
            self.respond(200,json.dumps({'reference':ref,'documents_folder':relative}).encode(),'application/json')
        except (ValueError,TypeError,binascii.Error,json.JSONDecodeError):self.error_json(400,'Malformed request')
        except Exception as exc:
            print('Submission error:',repr(exc));self.error_json(500,'Could not save. Check folder permissions and whether Excel is open.')

def main():
    DATA.mkdir(parents=True,exist_ok=True)
    with LOCK:refresh_workbook()
    host='127.0.0.1';port=8765
    server=ThreadingHTTPServer((host,port),Handler)
    url=f'http://{host}:{port}'
    print('Northstar Motor local portal:',url)
    print('Excel workbook:',DATA/'insurance_submissions.xlsx')
    print('Documents:',UPLOADS)
    print('Press Ctrl+C to stop. Keep this window open while using the portal.')
    threading.Timer(1,lambda:webbrowser.open(url)).start()
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=='__main__':main()
