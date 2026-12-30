#!/usr/bin/env python3
"""Local-only motor insurance demo server. Python standard library only."""
import base64, binascii, datetime, io, json, os, re, shutil, sys, threading, traceback, uuid, webbrowser, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from xml.sax.saxutils import escape
PROJECT_ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(PROJECT_ROOT))
from Agents.Evidence_Requirements import analyze_application, analyze_reference
from Agents.Evidence_Requirements.evidence_agent import _extract_text
ROOT=Path(__file__).resolve().parent
DATA=Path(os.environ.get('AUTO_DATA_DIR',str(PROJECT_ROOT/'data'))).expanduser().resolve()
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

def existing_policies():
    policies=[]
    seen=set()
    for source in DATA.glob('*.jsonl'):
        workflow=source.stem
        for line in source.read_text(encoding='utf-8').splitlines():
            if not line.strip():
                continue
            record=json.loads(line)
            fields=record.get('fields',{})
            policy_number=(fields.get('Policy number') or fields.get('Policy Number') or '').strip()
            if not policy_number and workflow == 'new_business':
                policy_number=record.get('reference','')
            if not policy_number:
                continue
            key=policy_number.lower()
            if key in seen:
                continue
            seen.add(key)
            policy={
                'policy_number':policy_number,
                'reference':record.get('reference',''),
                'policyholder':fields.get('Policyholder name') or fields.get('Full name') or fields.get('Policyholder') or '',
                'vehicle_registration':fields.get('Vehicle registration') or fields.get('Registration number') or fields.get('Vehicle registration number') or '',
                'expiry_date':fields.get('Policy expiry date') or fields.get('Policy expiry') or '',
                'workflow':workflow.replace('_',' ').title(),
            }
            policies.append(policy)
    policies.sort(key=lambda item:(item['policyholder'].lower(),item['policy_number'].lower()))
    return policies

def policy_record(reference):
    for source in DATA.glob('*.jsonl'):
        for line in source.read_text(encoding='utf-8').splitlines():
            if not line.strip():
                continue
            record=json.loads(line)
            if record.get('reference') == reference:
                return record
    return None

CONFIDENCE_STOP_WORDS = {
    'a','an','and','at','for','from','in','is','of','on','or','the','to','with','yes','no','true','false'
}

def confidence_words(value):
    words=set(re.findall(r'[A-Za-z0-9]+',str(value).lower()))
    return {word for word in words if len(word) >= 2 and word not in CONFIDENCE_STOP_WORDS}

def search_confidence():
    rows=[]
    for source in DATA.glob('*.jsonl'):
        for line in source.read_text(encoding='utf-8').splitlines():
            if not line.strip():
                continue
            record=json.loads(line)
            fields=record.get('fields',{})
            target_words=set()
            for value in fields.values():
                if isinstance(value,(dict,list)):
                    continue
                target_words.update(confidence_words(value))

            policy_number=(
                fields.get('Policy number')
                or fields.get('Policy Number')
                or record.get('reference','')
            )
            documents_folder=record.get('documents_folder','')
            folder=(PROJECT_ROOT/documents_folder).resolve() if documents_folder else None
            if folder:
                try:
                    folder.relative_to(PROJECT_ROOT.resolve())
                except ValueError:
                    folder=None
            for document in record.get('documents',[]):
                document_path=(folder/document).resolve() if folder else None
                text=''
                if document_path and document_path.is_file():
                    try:
                        text=_extract_text(document_path,[])
                    except Exception:
                        text=''
                document_words=confidence_words(text)
                matched=target_words & document_words
                score=round((len(matched)/len(target_words))*100,1) if target_words else 0.0
                rows.append({
                    'policy_reference':record.get('reference',''),
                    'policy_number':str(policy_number or ''),
                    'document':document,
                    'confidence':score,
                    'matched_words':sorted(matched),
                    'target_words':sorted(target_words),
                })
    rows.sort(key=lambda row:(row['policy_reference'],row['document']))
    return rows

def schema_sections_for(reference):
    for source in DATA.glob('*.jsonl'):
        for line in source.read_text(encoding='utf-8').splitlines():
            if line.strip() and json.loads(line).get('reference')==reference:
                for kind in SCHEMA:
                    if kind.lower().replace(' ','_')==source.stem:
                        return SCHEMA[kind]
    return []

def schema_fields_for(reference):
    return [field for _,section in schema_sections_for(reference) for field in section]

class Handler(BaseHTTPRequestHandler):
    def respond(self,code,body,ctype):
        self.send_response(code);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(body)
    def error_json(self,code,msg):self.respond(code,json.dumps({'error':msg}).encode(),'application/json')
    def do_GET(self):
        path=urlparse(self.path).path
        print('GET',path,flush=True)
        try:
            if path in ('/','/index.html'):
                self.respond(200,(ROOT/'index.html').read_bytes(),'text/html; charset=utf-8')
            elif path=='/policy.html':
                self.respond(200,(ROOT/'policy.html').read_bytes(),'text/html; charset=utf-8')
            elif path=='/keywordSearch_ConfidenceLevel.html':
                self.respond(200,(ROOT/'keywordSearch_ConfidenceLevel.html').read_bytes(),'text/html; charset=utf-8')
            elif path=='/api/search-confidence':
                self.respond(200,json.dumps(search_confidence()).encode(),'application/json')
            elif path.startswith('/api/evidence/'):
                reference=path.removeprefix('/api/evidence/')
                if not re.fullmatch(r'[A-Za-z0-9-]+',reference):
                    return self.error_json(400,'Invalid reference')
                self.respond(200,json.dumps(analyze_reference(reference,DATA,PROJECT_ROOT)).encode(),'application/json')
            elif path=='/api/policies':
                self.respond(200,json.dumps(existing_policies()).encode(),'application/json')
            elif path.startswith('/api/policies/'):
                reference=path.removeprefix('/api/policies/')
                if not re.fullmatch(r'[A-Za-z0-9-]+',reference):
                    return self.error_json(400,'Invalid reference')
                record=policy_record(reference)
                if not record:
                    return self.error_json(404,'Policy not found')
                record=dict(record)
                stored=record.get('fields',{})
                record['available_fields']=[[f[0],f[1],f[3]] for f in schema_fields_for(reference) if f[0] not in stored]
                record['sections']=[[title,[f[0] for f in section]] for title,section in schema_sections_for(reference)]
                self.respond(200,json.dumps(record).encode(),'application/json')
            elif path=='/api/workbook':
                with LOCK:
                    refresh_workbook();body=(DATA/'insurance_submissions.xlsx').read_bytes()
                self.send_response(200);self.send_header('Content-Type','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');self.send_header('Content-Disposition','attachment; filename="insurance_submissions.xlsx"');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
            else:self.error_json(404,'Not found')
        except Exception as exc:
            print('GET error:',repr(exc),flush=True)
            traceback.print_exc()
    def do_POST(self):
        path=urlparse(self.path).path
        if path=='/api/validate':
            try:
                length=int(self.headers.get('Content-Length','0'))
                if length<=0 or length>MAX_REQUEST:return self.error_json(413,'Request too large')
                request=json.loads(self.rfile.read(length))
                kind=request.get('type');fields=request.get('fields');attachments=request.get('attachments',[])
                if kind!='New Business' or not isinstance(fields,dict) or not isinstance(attachments,list) or not attachments:
                    return self.error_json(400,'Invalid validation request')
                DATA.mkdir(parents=True,exist_ok=True)
                folder=DATA/'.validation'/uuid.uuid4().hex
                folder.mkdir(parents=True)
                try:
                    total=0
                    for i,att in enumerate(attachments,1):
                        if not isinstance(att,dict) or not isinstance(att.get('name'),str) or not isinstance(att.get('data'),str):
                            return self.error_json(400,'Invalid attachment')
                        raw=base64.b64decode(att['data'],validate=True)
                        if len(raw)>MAX_FILE:return self.error_json(413,'A file exceeds 8 MB')
                        total+=len(raw)
                        if total>MAX_TOTAL:return self.error_json(413,'Attachments exceed 20 MB')
                        name=Path(att['name'].replace('\\','/')).name
                        name=re.sub(r'[^A-Za-z0-9._ -]','_',name).strip(' .')[:100] or 'document'
                        (folder/f'{i:02d}_{name}').write_bytes(raw)
                    result=analyze_application(kind,fields,folder,PROJECT_ROOT)
                    self.respond(200,json.dumps(result).encode(),'application/json')
                finally:
                    shutil.rmtree(folder,ignore_errors=True)
            except (ValueError,TypeError,binascii.Error,json.JSONDecodeError) as exc:
                details=traceback.format_exc()
                print('Validation request error:\n'+details)
                self.respond(400,json.dumps({'error':'Malformed request','exception_type':type(exc).__name__,'details':details}).encode(),'application/json')
                return
            except Exception as exc:
                details=traceback.format_exc()
                print('Validation error:\n'+details)
                self.respond(500,json.dumps({'error':'Could not validate application','exception_type':type(exc).__name__,'details':details}).encode(),'application/json')
                return
            return
        if path!='/api/submit':return self.error_json(404,'Not found')
        try:
            length=int(self.headers.get('Content-Length','0'))
            if length<=0 or length>MAX_REQUEST:return self.error_json(413,'Request too large')
            request=json.loads(self.rfile.read(length))
            kind=request.get('type');fields=request.get('fields');attachments=request.get('attachments',[])
            if kind not in SCHEMA or not isinstance(fields,dict) or not isinstance(attachments,list):return self.error_json(400,'Invalid submission')
            if not attachments:return self.error_json(400,'At least one supporting document is required')
            expected={f[0]:f for _,section in SCHEMA[kind] for f in section}
            if any(k not in expected for k in fields):return self.error_json(400,'Unknown form field')
            for label,typ,_,required in expected.values():
                v=fields.get(label,'')
                if not isinstance(v,(str,bool,int,float)) or (required and not str(v).strip()):return self.error_json(400,'Missing or invalid '+label)
                if label=='Mobile number' and not re.fullmatch(r'[0-9]{10}',str(v)):return self.error_json(400,'Mobile number must be exactly 10 digits')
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
                relative=str(folder.relative_to(PROJECT_ROOT)) if folder.is_relative_to(PROJECT_ROOT) else str(folder)
                record={'reference':ref,'submitted_at':datetime.datetime.now().astimezone().isoformat(timespec='seconds'),'documents_folder':relative,'documents':filenames,'fields':fields}
                DATA.mkdir(parents=True,exist_ok=True)
                with (DATA/(kind.lower().replace(' ','_')+'.jsonl')).open('a',encoding='utf-8') as f:f.write(json.dumps(record,ensure_ascii=False)+'\n')
                refresh_workbook()
            self.respond(200,json.dumps({'reference':ref,'documents_folder':relative}).encode(),'application/json')
        except (ValueError,TypeError,binascii.Error,json.JSONDecodeError):self.error_json(400,'Malformed request')
        except Exception as exc:
            print('Submission error:',repr(exc));self.error_json(500,'Could not save. Check folder permissions and whether Excel is open.')

    def do_PATCH(self):
        path=urlparse(self.path).path
        if not path.startswith('/api/policies/'):
            return self.error_json(404,'Not found')
        reference=path.removeprefix('/api/policies/')
        if not re.fullmatch(r'[A-Za-z0-9-]+',reference):
            return self.error_json(400,'Invalid reference')
        try:
            length=int(self.headers.get('Content-Length','0'))
            if length<=0 or length>MAX_REQUEST:
                return self.error_json(413,'Request too large')
            request=json.loads(self.rfile.read(length))
            fields=request.get('fields')
            if not isinstance(fields,dict):
                return self.error_json(400,'Invalid policy update')
            attachments=request.get('attachments',[])
            if not isinstance(attachments,list):
                return self.error_json(400,'Invalid attachments')
            documents_to_delete=request.get('documents_to_delete',[])
            if not isinstance(documents_to_delete,list) or any(not isinstance(name,str) for name in documents_to_delete):
                return self.error_json(400,'Invalid documents to delete')
            replace_documents=request.get('replace_documents',[])
            if not isinstance(replace_documents,list) or any(not isinstance(name,str) for name in replace_documents):
                return self.error_json(400,'Invalid replacement documents')
            record=policy_record(reference)
            if not record:
                return self.error_json(404,'Policy not found')
            source=None
            for candidate in DATA.glob('*.jsonl'):
                for line in candidate.read_text(encoding='utf-8').splitlines():
                    if line.strip() and json.loads(line).get('reference') == reference:
                        source=candidate
                        break
                if source:
                    break
            if not source:
                return self.error_json(404,'Policy not found')
            existing=record.get('fields',{})
            schema_fields=schema_fields_for(reference)
            allowed=set(existing)|{f[0] for f in schema_fields}
            if any(key not in allowed for key in fields):
                return self.error_json(400,'Unknown policy field')
            if any(not isinstance(value,(str,bool,int,float)) for value in fields.values()):
                return self.error_json(400,'Invalid policy field value')
            required_labels={f[0] for f in schema_fields if f[3]}
            blank_required=next((label for label,value in fields.items() if label in required_labels and not str(value).strip()),None)
            if blank_required:
                return self.error_json(400,'Missing or invalid '+blank_required)
            if 'Mobile number' in fields and not re.fullmatch(r'[0-9]{10}',str(fields['Mobile number'])):
                return self.error_json(400,'Mobile number must be exactly 10 digits')
            with LOCK:
                documents_folder=record.get('documents_folder','')
                folder=(PROJECT_ROOT/documents_folder).resolve() if documents_folder else None
                if folder:
                    try:
                        folder.relative_to(PROJECT_ROOT.resolve())
                    except ValueError:
                        folder=None
                existing_documents=list(record.get('documents',[]))
                if folder:
                    if documents_to_delete:
                        if folder is None or not folder.is_dir():
                            return self.error_json(404,'Policy documents folder not found')
                        for name in documents_to_delete:
                            safe_name=Path(name.replace('\\','/')).name
                            if safe_name != name:
                                return self.error_json(400,'Invalid document name')
                            if safe_name in existing_documents:
                                document_path=(folder/safe_name).resolve()
                                try:
                                    document_path.relative_to(folder)
                                except ValueError:
                                    continue
                                if document_path.is_file():
                                    document_path.unlink()
                                existing_documents.remove(safe_name)
                if attachments:
                    if folder is None or not folder.is_dir():
                        return self.error_json(404,'Policy documents folder not found')
                    decoded=[]
                    total=0
                    for attachment in attachments:
                        if not isinstance(attachment,dict) or not isinstance(attachment.get('name'),str) or not isinstance(attachment.get('data'),str):
                            return self.error_json(400,'Invalid attachment')
                        raw=base64.b64decode(attachment['data'],validate=True)
                        if len(raw)>MAX_FILE:
                            return self.error_json(413,'A file exceeds 8 MB')
                        total+=len(raw)
                        if total>MAX_TOTAL:
                            return self.error_json(413,'Attachments exceed 20 MB')
                        name=Path(attachment['name'].replace('\\','/')).name
                        name=re.sub(r'[^A-Za-z0-9._ -]','_',name).strip(' .')[:100] or 'document'
                        decoded.append((name,raw))
                    for index,(name,raw) in enumerate(decoded,1):
                        filename=name
                        existing_match=next((document_name for document_name in existing_documents if document_name.lower()==filename.lower()),None)
                        replace_names={document_name.lower() for document_name in replace_documents}
                        if existing_match and filename.lower() not in replace_names:
                            return self.error_json(409,'Replacement confirmation required for '+filename)
                        if existing_match and filename.lower() in replace_names:
                            (folder/existing_match).write_bytes(raw)
                            continue
                        if (folder/filename).exists():
                            if filename.lower() in replace_names:
                                (folder/filename).write_bytes(raw)
                                if filename not in existing_documents:
                                    existing_documents.append(filename)
                                continue
                            return self.error_json(409,'Replacement confirmation required for '+filename)
                        (folder/filename).write_bytes(raw)
                        existing_documents.append(filename)
                updated_lines=[]
                changed=False
                for line in source.read_text(encoding='utf-8').splitlines():
                    if not line.strip():
                        continue
                    item=json.loads(line)
                    if item.get('reference') == reference:
                        item['fields']=dict(existing)
                        item['fields'].update(fields)
                        item['documents']=list(existing_documents)
                        changed=True
                    updated_lines.append(json.dumps(item,ensure_ascii=False))
                if not changed:
                    return self.error_json(404,'Policy not found')
                source.write_text('\n'.join(updated_lines)+('\n' if updated_lines else ''),encoding='utf-8')
                refresh_workbook()
            updated_record=policy_record(reference) or {}
            self.respond(200,json.dumps({'reference':reference,'fields':updated_record.get('fields',{}),'documents':updated_record.get('documents',[])}).encode(),'application/json')
        except (ValueError,TypeError,binascii.Error,json.JSONDecodeError):
            self.error_json(400,'Malformed request')
        except Exception as exc:
            print('Policy update error:',repr(exc))
            self.error_json(500,'Could not update policy')

def main():
    DATA.mkdir(parents=True,exist_ok=True)
    with LOCK:refresh_workbook()
    host='127.0.0.1';port=int(os.environ.get('PORT','8765'))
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
