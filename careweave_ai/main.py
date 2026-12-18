from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Header
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime, timezone
from pathlib import Path
import sqlite3, hashlib, secrets, shutil, json

BASE = Path(__file__).resolve().parent
DB = BASE / 'careweave.db'
UPLOADS = BASE / 'uploads'
UPLOADS.mkdir(exist_ok=True)
app = FastAPI(title='CareWeave AI API', version='1.0.0', description='Healthcare continuity coordination prototype. Demo data only; not for clinical use.')
TOKENS = {}

ROLES = {'patient','doctor','hospital','admin'}

def db():
    con=sqlite3.connect(DB); con.row_factory=sqlite3.Row
    return con

def pw_hash(p): return hashlib.sha256(('careweave-demo:'+p).encode()).hexdigest()

def init_db():
    con=db(); cur=con.cursor()
    cur.executescript('''
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,email TEXT UNIQUE NOT NULL,password_hash TEXT NOT NULL,role TEXT NOT NULL,organization TEXT DEFAULT '',phone TEXT DEFAULT '',created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS records(id INTEGER PRIMARY KEY AUTOINCREMENT,patient_id INTEGER NOT NULL,title TEXT NOT NULL,category TEXT NOT NULL,notes TEXT DEFAULT '',file_path TEXT DEFAULT '',record_date TEXT NOT NULL,created_by INTEGER NOT NULL,created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS reminders(id INTEGER PRIMARY KEY AUTOINCREMENT,patient_id INTEGER NOT NULL,title TEXT NOT NULL,details TEXT DEFAULT '',reminder_type TEXT NOT NULL,due_at TEXT NOT NULL,language TEXT DEFAULT 'en',voice_path TEXT DEFAULT '',status TEXT DEFAULT 'pending',acknowledged_at TEXT DEFAULT '',created_by INTEGER NOT NULL,created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS appointments(id INTEGER PRIMARY KEY AUTOINCREMENT,patient_id INTEGER NOT NULL,provider TEXT NOT NULL,reason TEXT DEFAULT '',scheduled_at TEXT NOT NULL,status TEXT DEFAULT 'scheduled',created_by INTEGER NOT NULL,created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS diagnostic_tests(id INTEGER PRIMARY KEY AUTOINCREMENT,patient_id INTEGER NOT NULL,test_name TEXT NOT NULL,centre TEXT NOT NULL,status TEXT DEFAULT 'recommended',scheduled_at TEXT DEFAULT '',report_note TEXT DEFAULT '',created_by INTEGER NOT NULL,created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS pharmacy_requests(id INTEGER PRIMARY KEY AUTOINCREMENT,patient_id INTEGER NOT NULL,item_label TEXT NOT NULL,prescription_reference TEXT NOT NULL,pharmacy TEXT NOT NULL,status TEXT DEFAULT 'request_logged',created_by INTEGER NOT NULL,created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY AUTOINCREMENT,patient_id INTEGER NOT NULL,title TEXT NOT NULL,description TEXT NOT NULL,severity TEXT DEFAULT 'info',source TEXT DEFAULT '',status TEXT DEFAULT 'open',created_at TEXT NOT NULL,resolved_by INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,actor_id INTEGER NOT NULL,action TEXT NOT NULL,entity TEXT NOT NULL,entity_id INTEGER DEFAULT 0,created_at TEXT NOT NULL);
    ''')
    if cur.execute('SELECT COUNT(*) FROM users').fetchone()[0]==0:
        demo=[('Aarav Patient','patient@careweave.demo','patient','Demo patient'),('Dr. Meera Rao','doctor@careweave.demo','doctor','CareWeave Medical Group'),('Sunrise Hospital Admin','hospital@careweave.demo','hospital','Sunrise Hospital'),('Platform Admin','admin@careweave.demo','admin','CareWeave AI')]
        for n,e,r,o in demo: cur.execute('INSERT INTO users(name,email,password_hash,role,organization,created_at) VALUES(?,?,?,?,?,?)',(n,e,pw_hash('CareWeave@123'),r,o,now()))
        p=cur.execute("SELECT id FROM users WHERE role='patient'").fetchone()[0]
        d=cur.execute("SELECT id FROM users WHERE role='doctor'").fetchone()[0]
        h=cur.execute("SELECT id FROM users WHERE role='hospital'").fetchone()[0]
        # Demo care records intentionally contain no medication or prescription defaults.
        cur.execute('INSERT INTO records(patient_id,title,category,notes,record_date,created_by,created_at) VALUES(?,?,?,?,?,?,?)',(p,'Initial consultation note','consultation','Fictional demo record. Review details with a qualified clinician.','2026-12-12',d,now()))
        cur.execute('INSERT INTO appointments(patient_id,provider,reason,scheduled_at,created_by,created_at) VALUES(?,?,?,?,?,?)',(p,'Dr. Meera Rao','General follow-up demonstration','2027-01-05T10:30',h,now()))
        cur.execute('INSERT INTO alerts(patient_id,title,description,severity,source,created_at) VALUES(?,?,?,?,?,?)',(p,'Report review status unknown','A demo report-review step has not been recorded. This is a workflow reminder, not a clinical finding.','info','Demo workflow',now()))
    con.commit(); con.close()

def now(): return datetime.now(timezone.utc).isoformat()
init_db()

class Login(BaseModel): email:str; password:str
class RecordIn(BaseModel): patient_id:Optional[int]=None; title:str; category:str='other'; notes:str=''; record_date:str=Field(default_factory=lambda:datetime.now().date().isoformat())
class ReminderIn(BaseModel): patient_id:Optional[int]=None; title:str; details:str=''; reminder_type:str='personal'; due_at:str; language:str='en'
class AppointmentIn(BaseModel): patient_id:Optional[int]=None; provider:str; reason:str=''; scheduled_at:str
class StatusIn(BaseModel): status:str
class AlertResolve(BaseModel): note:str='Reviewed by authorized user'

@app.get('/')
def home(): return FileResponse(BASE/'static'/'index.html')
app.mount('/static',StaticFiles(directory=BASE/'static'),name='static')
app.mount('/uploads',StaticFiles(directory=UPLOADS),name='uploads')

def current_user(authorization:Optional[str]=Header(None)):
    if not authorization or not authorization.startswith('Bearer '): raise HTTPException(401,'Please sign in')
    token=authorization[7:]; uid=TOKENS.get(token)
    if not uid: raise HTTPException(401,'Session expired. Sign in again.')
    con=db(); u=con.execute('SELECT id,name,email,role,organization,phone FROM users WHERE id=?',(uid,)).fetchone(); con.close()
    if not u: raise HTTPException(401,'User not found')
    return dict(u)

def audit(user,action,entity,eid=0):
    con=db(); con.execute('INSERT INTO audit(actor_id,action,entity,entity_id,created_at) VALUES(?,?,?,?,?)',(user['id'],action,entity,eid,now())); con.commit(); con.close()

def patient_scope(user, requested=None):
    if user['role']=='patient': return user['id']
    if requested: return requested
    con=db(); p=con.execute("SELECT id FROM users WHERE role='patient' ORDER BY id LIMIT 1").fetchone(); con.close()
    if not p: raise HTTPException(404,'No patient available')
    return p['id']

@app.post('/api/login')
def login(data:Login):
    con=db(); u=con.execute('SELECT * FROM users WHERE email=? AND password_hash=?',(data.email.lower(),pw_hash(data.password))).fetchone(); con.close()
    if not u: raise HTTPException(401,'Invalid email or password')
    token=secrets.token_urlsafe(32); TOKENS[token]=u['id']
    return {'token':token,'user':{'id':u['id'],'name':u['name'],'email':u['email'],'role':u['role'],'organization':u['organization']}}
@app.post('/api/logout')
def logout(user=Depends(current_user),authorization:Optional[str]=Header(None)):
    TOKENS.pop(authorization[7:],None); return {'message':'Signed out'}
@app.get('/api/me')
def me(user=Depends(current_user)): return user

@app.get('/api/dashboard')
def dashboard(patient_id:Optional[int]=None,user=Depends(current_user)):
    pid=patient_scope(user,patient_id)
    con=db()
    def count(sql,args=()): return con.execute(sql,args).fetchone()[0]
    result={'user':user,'patient_id':pid,'records':count('SELECT COUNT(*) FROM records WHERE patient_id=?',(pid,)),'reminders_pending':count("SELECT COUNT(*) FROM reminders WHERE patient_id=? AND status='pending'",(pid,)),'appointments':count("SELECT COUNT(*) FROM appointments WHERE patient_id=? AND status='scheduled'",(pid,)),'open_alerts':count("SELECT COUNT(*) FROM alerts WHERE patient_id=? AND status='open'",(pid,)),'recent_records':[dict(x) for x in con.execute('SELECT * FROM records WHERE patient_id=? ORDER BY id DESC LIMIT 5',(pid,))],'reminders':[dict(x) for x in con.execute('SELECT * FROM reminders WHERE patient_id=? ORDER BY due_at LIMIT 6',(pid,))],'appointments_list':[dict(x) for x in con.execute('SELECT * FROM appointments WHERE patient_id=? ORDER BY scheduled_at LIMIT 6',(pid,))],'alerts':[dict(x) for x in con.execute('SELECT * FROM alerts WHERE patient_id=? ORDER BY id DESC',(pid,))]}
    con.close(); return result

@app.get('/api/patients')
def patients(user=Depends(current_user)):
    if user['role']=='patient': return [user]
    con=db(); rows=con.execute("SELECT id,name,email,role,organization,phone FROM users WHERE role='patient' ORDER BY name").fetchall(); con.close(); return [dict(r) for r in rows]
@app.post('/api/patients')
def add_patient(payload:dict,user=Depends(current_user)):
    if user['role'] not in ('hospital','admin'): raise HTTPException(403,'Only hospital or admin can register a patient')
    name=str(payload.get('name','')).strip(); email=str(payload.get('email','')).strip().lower(); password=str(payload.get('password','CareWeave@123'))
    if not name or not email: raise HTTPException(400,'Name and email are required')
    con=db()
    try:
        cur=con.execute("INSERT INTO users(name,email,password_hash,role,organization,phone,created_at) VALUES(?,?,?,'patient',?,?,?)",(name,email,pw_hash(password),user.get('organization',''),str(payload.get('phone','')),now())); con.commit(); uid=cur.lastrowid
    except sqlite3.IntegrityError: con.close(); raise HTTPException(409,'Email already registered')
    con.close(); audit(user,'registered patient','user',uid); return {'id':uid,'name':name,'email':email,'temporary_password':password}

@app.get('/api/records')
def records(patient_id:Optional[int]=None,user=Depends(current_user)):
    pid=patient_scope(user,patient_id); con=db(); rows=con.execute('SELECT r.*,u.name AS created_by_name FROM records r LEFT JOIN users u ON u.id=r.created_by WHERE patient_id=? ORDER BY record_date DESC,id DESC',(pid,)).fetchall(); con.close(); return [dict(r) for r in rows]
@app.post('/api/records')
def add_record(data:RecordIn,user=Depends(current_user)):
    pid=patient_scope(user,data.patient_id)
    con=db(); cur=con.execute('INSERT INTO records(patient_id,title,category,notes,record_date,created_by,created_at) VALUES(?,?,?,?,?,?,?)',(pid,data.title,data.category,data.notes,data.record_date,user['id'],now())); con.commit(); rid=cur.lastrowid; con.close(); audit(user,'created record','record',rid); return {'id':rid,'message':'Record saved'}
@app.post('/api/records/{rid}/file')
def upload_record(rid:int,file:UploadFile=File(...),user=Depends(current_user)):
    if file.size and file.size>15*1024*1024: raise HTTPException(413,'Maximum file size is 15 MB')
    con=db(); r=con.execute('SELECT * FROM records WHERE id=?',(rid,)).fetchone();
    if not r: con.close(); raise HTTPException(404,'Record not found')
    if user['role']=='patient' and r['patient_id']!=user['id']: con.close(); raise HTTPException(403,'Not allowed')
    safe=Path(file.filename).name.replace(' ','_'); name=f'{secrets.token_hex(6)}_{safe}'; path=UPLOADS/name
    with path.open('wb') as out: shutil.copyfileobj(file.file,out)
    con.execute('UPDATE records SET file_path=? WHERE id=?',(f'/uploads/{name}',rid)); con.commit(); con.close(); audit(user,'uploaded document','record',rid); return {'file_path':f'/uploads/{name}'}

@app.get('/api/reminders')
def reminders(patient_id:Optional[int]=None,user=Depends(current_user)):
    pid=patient_scope(user,patient_id); con=db(); rows=con.execute('SELECT * FROM reminders WHERE patient_id=? ORDER BY due_at DESC',(pid,)).fetchall(); con.close(); return [dict(r) for r in rows]
@app.post('/api/reminders')
def add_reminder(data:ReminderIn,user=Depends(current_user)):
    pid=patient_scope(user,data.patient_id)
    if not data.title.strip(): raise HTTPException(400,'Reminder title is required')
    con=db(); cur=con.execute('INSERT INTO reminders(patient_id,title,details,reminder_type,due_at,language,created_by,created_at) VALUES(?,?,?,?,?,?,?,?)',(pid,data.title,data.details,data.reminder_type,data.due_at,data.language,user['id'],now())); con.commit(); rid=cur.lastrowid; con.close(); audit(user,'created reminder','reminder',rid); return {'id':rid,'message':'Reminder created. No medication was assumed or added.'}
@app.post('/api/reminders/{rid}/voice')
def reminder_voice(rid:int,file:UploadFile=File(...),user=Depends(current_user)):
    con=db(); r=con.execute('SELECT * FROM reminders WHERE id=?',(rid,)).fetchone()
    if not r: con.close(); raise HTTPException(404,'Reminder not found')
    if user['role']=='patient' and r['patient_id']!=user['id']: con.close(); raise HTTPException(403,'Not allowed')
    ext=Path(file.filename or 'voice.webm').suffix or '.webm'; name=f'voice_{secrets.token_hex(8)}{ext}'; path=UPLOADS/name
    with path.open('wb') as out: shutil.copyfileobj(file.file,out)
    con.execute('UPDATE reminders SET voice_path=? WHERE id=?',(f'/uploads/{name}',rid)); con.commit(); con.close(); audit(user,'attached recorded voice','reminder',rid); return {'voice_path':f'/uploads/{name}'}
@app.patch('/api/reminders/{rid}')
def update_reminder(rid:int,data:StatusIn,user=Depends(current_user)):
    if data.status not in ('pending','completed','paused'): raise HTTPException(400,'Invalid reminder status')
    con=db(); r=con.execute('SELECT * FROM reminders WHERE id=?',(rid,)).fetchone()
    if not r: con.close(); raise HTTPException(404,'Reminder not found')
    if user['role']=='patient' and r['patient_id']!=user['id']: con.close(); raise HTTPException(403,'Not allowed')
    con.execute('UPDATE reminders SET status=?,acknowledged_at=? WHERE id=?',(data.status,now() if data.status=='completed' else '',rid)); con.commit(); con.close(); audit(user,f'reminder {data.status}','reminder',rid); return {'message':f'Reminder marked {data.status}'}
@app.delete('/api/reminders/{rid}')
def delete_reminder(rid:int,user=Depends(current_user)):
    con=db(); r=con.execute('SELECT * FROM reminders WHERE id=?',(rid,)).fetchone()
    if not r: con.close(); raise HTTPException(404,'Reminder not found')
    if user['role']=='patient' and r['patient_id']!=user['id']: con.close(); raise HTTPException(403,'Not allowed')
    con.execute('DELETE FROM reminders WHERE id=?',(rid,)); con.commit(); con.close(); audit(user,'deleted reminder','reminder',rid); return {'message':'Reminder deleted'}

@app.get('/api/appointments')
def appointments(patient_id:Optional[int]=None,user=Depends(current_user)):
    pid=patient_scope(user,patient_id); con=db(); rows=con.execute('SELECT * FROM appointments WHERE patient_id=? ORDER BY scheduled_at',(pid,)).fetchall(); con.close(); return [dict(r) for r in rows]
@app.post('/api/appointments')
def add_appointment(data:AppointmentIn,user=Depends(current_user)):
    pid=patient_scope(user,data.patient_id)
    con=db(); cur=con.execute('INSERT INTO appointments(patient_id,provider,reason,scheduled_at,created_by,created_at) VALUES(?,?,?,?,?,?)',(pid,data.provider,data.reason,data.scheduled_at,user['id'],now())); con.commit(); aid=cur.lastrowid; con.close(); audit(user,'created appointment','appointment',aid); return {'id':aid,'message':'Appointment saved'}
@app.patch('/api/appointments/{aid}')
def appointment_status(aid:int,data:StatusIn,user=Depends(current_user)):
    if data.status not in ('scheduled','completed','cancelled'): raise HTTPException(400,'Invalid status')
    con=db(); cur=con.execute('UPDATE appointments SET status=? WHERE id=?',(data.status,aid)); con.commit(); con.close()
    if not cur.rowcount: raise HTTPException(404,'Appointment not found')
    audit(user,'updated appointment','appointment',aid); return {'message':'Appointment updated'}

@app.get('/api/journey')
def journey(patient_id:Optional[int]=None,user=Depends(current_user)):
    pid=patient_scope(user,patient_id); con=db(); items=[]
    for r in con.execute('SELECT title,category,record_date AS at,notes FROM records WHERE patient_id=?',(pid,)): items.append({'title':r['title'],'type':r['category'],'at':r['at'],'status':'Completed','detail':r['notes']})
    for r in con.execute('SELECT title,reminder_type AS type,due_at AS at,details,status FROM reminders WHERE patient_id=?',(pid,)): items.append({'title':r['title'],'type':r['type'],'at':r['at'],'status':'Pending' if r['status']=='pending' else r['status'].title(),'detail':r['details']})
    for r in con.execute('SELECT provider AS title,reason AS detail,scheduled_at AS at,status FROM appointments WHERE patient_id=?',(pid,)): items.append({'title':'Appointment: '+r['title'],'type':'appointment','at':r['at'],'status':r['status'].title(),'detail':r['detail']})
    con.close(); return sorted(items,key=lambda x:x['at'],reverse=True)

@app.get('/api/ai/care-gaps')
def care_gaps(patient_id:Optional[int]=None,user=Depends(current_user)):
    pid=patient_scope(user,patient_id); con=db(); gaps=[]
    for r in con.execute("SELECT * FROM reminders WHERE patient_id=? AND status='pending'",(pid,)): gaps.append({'title':'Reminder awaiting acknowledgement','detail':f"'{r['title']}' has no completion acknowledgement. This does not prove the activity was missed.",'source':f"Reminder #{r['id']}",'confidence':'High — based on recorded workflow status','severity':'info'})
    for a in con.execute("SELECT * FROM alerts WHERE patient_id=? AND status='open'",(pid,)): gaps.append({'title':a['title'],'detail':a['description'],'source':a['source'],'confidence':'Demo rule — requires human verification','severity':a['severity']})
    for r in con.execute("SELECT * FROM records WHERE patient_id=? AND category='report' AND notes NOT LIKE '%reviewed%'",(pid,)): gaps.append({'title':'Report review not recorded','detail':'A report exists, but the prototype has no recorded doctor-review confirmation.','source':r['title'],'confidence':'Workflow check, not clinical analysis','severity':'warning'})
    con.close(); return {'mode':'SIMULATED CARE-CONTINUITY CHECK','gaps':gaps,'disclaimer':'These are workflow signals from entered demo data, not diagnoses or treatment recommendations. A qualified clinician must verify all clinical information.'}
@app.post('/api/alerts/{aid}/resolve')
def resolve_alert(aid:int,data:AlertResolve,user=Depends(current_user)):
    if user['role'] not in ('doctor','hospital','admin'): raise HTTPException(403,'Only care providers can review this alert')
    con=db(); cur=con.execute("UPDATE alerts SET status='resolved',resolved_by=? WHERE id=?",(user['id'],aid)); con.commit(); con.close()
    if not cur.rowcount: raise HTTPException(404,'Alert not found')
    audit(user,'reviewed alert: '+data.note,'alert',aid); return {'message':'Alert marked reviewed'}

@app.get('/api/diagnostics')
def diagnostics(patient_id:Optional[int]=None,user=Depends(current_user)):
    pid=patient_scope(user,patient_id); con=db(); rows=con.execute('SELECT * FROM diagnostic_tests WHERE patient_id=? ORDER BY id DESC',(pid,)).fetchall(); con.close(); return [dict(r) for r in rows]
@app.post('/api/diagnostics')
def add_diagnostic(payload:dict,user=Depends(current_user)):
    pid=patient_scope(user,payload.get('patient_id')); name=str(payload.get('test_name','')).strip(); centre=str(payload.get('centre','')).strip()
    if not name or not centre: raise HTTPException(400,'Test name and diagnostic centre are required')
    con=db(); cur=con.execute('INSERT INTO diagnostic_tests(patient_id,test_name,centre,scheduled_at,created_by,created_at) VALUES(?,?,?,?,?,?)',(pid,name,centre,str(payload.get('scheduled_at','')),user['id'],now())); con.commit(); rid=cur.lastrowid; con.close(); audit(user,'created diagnostic test','diagnostic_test',rid); return {'id':rid,'message':'Diagnostic test entry saved'}
@app.patch('/api/diagnostics/{tid}')
def update_diagnostic(tid:int,payload:dict,user=Depends(current_user)):
    status=str(payload.get('status',''))
    if status not in ('recommended','booked','sample_collected','report_uploaded','reviewed','cancelled'): raise HTTPException(400,'Invalid diagnostic status')
    con=db(); cur=con.execute('UPDATE diagnostic_tests SET status=?,report_note=? WHERE id=?',(status,str(payload.get('report_note','')),tid)); con.commit(); con.close()
    if not cur.rowcount: raise HTTPException(404,'Diagnostic entry not found')
    audit(user,'updated diagnostic status','diagnostic_test',tid); return {'message':'Diagnostic status updated'}
@app.get('/api/pharmacy-requests')
def pharmacy_requests(patient_id:Optional[int]=None,user=Depends(current_user)):
    pid=patient_scope(user,patient_id); con=db(); rows=con.execute('SELECT * FROM pharmacy_requests WHERE patient_id=? ORDER BY id DESC',(pid,)).fetchall(); con.close(); return [dict(r) for r in rows]
@app.post('/api/pharmacy-requests')
def add_pharmacy_request(payload:dict,user=Depends(current_user)):
    pid=patient_scope(user,payload.get('patient_id')); item=str(payload.get('item_label','')).strip(); ref=str(payload.get('prescription_reference','')).strip(); pharmacy=str(payload.get('pharmacy','')).strip()
    if not item or not ref or not pharmacy: raise HTTPException(400,'Item, prescription reference and pharmacy are required')
    con=db(); cur=con.execute('INSERT INTO pharmacy_requests(patient_id,item_label,prescription_reference,pharmacy,created_by,created_at) VALUES(?,?,?,?,?,?)',(pid,item,ref,pharmacy,user['id'],now())); con.commit(); rid=cur.lastrowid; con.close(); audit(user,'logged prescription-linked pharmacy request','pharmacy_request',rid); return {'id':rid,'message':'Demo request logged; no sale or prescription verification bypass occurred'}
@app.patch('/api/pharmacy-requests/{rid}')
def update_pharmacy_request(rid:int,payload:dict,user=Depends(current_user)):
    status=str(payload.get('status',''))
    if status not in ('request_logged','availability_confirmed','not_available','collected','cancelled'): raise HTTPException(400,'Invalid pharmacy request status')
    con=db(); cur=con.execute('UPDATE pharmacy_requests SET status=? WHERE id=?',(status,rid)); con.commit(); con.close()
    if not cur.rowcount: raise HTTPException(404,'Pharmacy request not found')
    audit(user,'updated pharmacy request','pharmacy_request',rid); return {'message':'Pharmacy request updated'}

@app.get('/api/audit')
def audit_logs(user=Depends(current_user)):
    if user['role']!='admin': raise HTTPException(403,'Admin access required')
    con=db(); rows=con.execute('SELECT a.*,u.name AS actor FROM audit a LEFT JOIN users u ON u.id=a.actor_id ORDER BY a.id DESC LIMIT 100').fetchall(); con.close(); return [dict(r) for r in rows]
@app.get('/api/health')
def health(): return {'status':'ok','app':'CareWeave AI','environment':'local demo','database':'sqlite'}
