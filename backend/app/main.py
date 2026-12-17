import os
from datetime import date, datetime, timedelta
from typing import Type
from fastapi import Depends, FastAPI, HTTPException, Query, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from jose import jwt, JWTError
from passlib.context import CryptContext
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session
from .database import Base, engine, get_db
from . import models as m, schemas as s

SECRET_KEY = os.getenv("SECRET_KEY", "local-demo-key-change-before-deployment-please")
ALGORITHM = "HS256"
pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
app = FastAPI(title="CampusOS College Management API", version="1.0.0")
origins = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
Base.metadata.create_all(bind=engine)

def serialize(obj):
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns}

def log(db, user, action):
    db.add(m.Activity(user_id=user.id if user else None, action=action))

def current_user(db: Session = Depends(get_db), authorization: str | None = None):
    # Authorization is read from the standard Bearer header below via Header dependency.
    raise RuntimeError("dependency override")

from fastapi import Header
def get_current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Login required")
    try:
        data = jwt.decode(authorization[7:], SECRET_KEY, algorithms=[ALGORITHM])
        user = db.get(m.User, int(data["sub"]))
        if not user or not user.active:
            raise HTTPException(401, "Account unavailable")
        return user
    except (JWTError, ValueError, KeyError):
        raise HTTPException(401, "Invalid or expired token")

def roles(*allowed):
    def check(user: m.User = Depends(get_current_user)):
        if user.role not in allowed:
            raise HTTPException(403, "You do not have permission for this action")
        return user
    return check

def seed():
    db = next(get_db())
    if not db.query(m.User).first():
        admin = m.User(name="Alex Morgan", email="admin@campus.edu", password_hash=pwd.hash("Admin123!"), role="admin")
        db.add(admin)
        db.flush()
        dept = m.Department(name="Computer Science", code="CSE", description="Computing and information technology")
        db.add(dept); db.flush()
        course = m.Course(name="BSc Computer Science", code="BSCS", department_id=dept.id, duration_semesters=6, fee_per_semester=18500)
        db.add(course); db.flush()
        teacher_user = m.User(name="Dr. Maya Patel", email="teacher@campus.edu", password_hash=pwd.hash("Teacher123!"), role="teacher")
        student_user = m.User(name="Jordan Lee", email="student@campus.edu", password_hash=pwd.hash("Student123!"), role="student")
        db.add_all([teacher_user, student_user]); db.flush()
        teacher = m.Teacher(user_id=teacher_user.id, employee_id="FAC-024", department_id=dept.id, subject="Data Structures", phone="+91 98765 43210")
        student = m.Student(user_id=student_user.id, registration_no="CS2026-001", course_id=course.id, semester=4, phone="+91 98765 40001", guardian_name="Taylor Lee")
        db.add_all([teacher, student]); db.flush()
        subject = m.Subject(name="Data Structures", code="CS204", course_id=course.id, semester=4, teacher_id=teacher.id)
        db.add(subject); db.flush()
        db.add_all([m.Attendance(student_id=student.id, subject_id=subject.id, status="present"), m.Fee(student_id=student.id, semester=4, amount=18500, paid_amount=12500, status="partial", reference="SIM-2026-0421")])
        db.add_all([m.Activity(user_id=admin.id, action="College workspace initialized"), m.Activity(user_id=admin.id, action="Spring semester records imported")])
        db.commit()
    db.close()
seed()

@app.get("/api/health")
def health():
    return {"status": "ok", "service": "CampusOS API"}

@app.post("/api/auth/login")
def login(data: s.LoginIn, db: Session = Depends(get_db)):
    user = db.query(m.User).filter(func.lower(m.User.email) == data.email.lower()).first()
    if not user or not pwd.verify(data.password, user.password_hash):
        raise HTTPException(401, "Email or password is incorrect")
    token = jwt.encode({"sub": str(user.id), "exp": datetime.utcnow() + timedelta(minutes=int(os.getenv("ACCESS_TOKEN_MINUTES", "480")))}, SECRET_KEY, algorithm=ALGORITHM)
    log(db, user, "Signed in"); db.commit()
    return {"access_token": token, "token_type": "bearer", "user": s.UserOut.model_validate(user).model_dump()}

@app.get("/api/auth/me")
def me(user: m.User = Depends(get_current_user)):
    return s.UserOut.model_validate(user).model_dump()

@app.get("/api/dashboard")
def dashboard(user: m.User = Depends(get_current_user), db: Session = Depends(get_db)):
    attendance = db.query(m.Attendance).all()
    paid = db.query(func.coalesce(func.sum(m.Fee.paid_amount), 0)).scalar()
    outstanding = db.query(func.coalesce(func.sum(m.Fee.amount - m.Fee.paid_amount), 0)).scalar()
    activities = db.query(m.Activity).order_by(m.Activity.created_at.desc()).limit(6).all()
    if user.role == "student":
        st = db.query(m.Student).filter_by(user_id=user.id).first()
        if st:
            attendance = [a for a in attendance if a.student_id == st.id]
            paid = db.query(func.coalesce(func.sum(m.Fee.paid_amount), 0)).filter(m.Fee.student_id == st.id).scalar()
            outstanding = db.query(func.coalesce(func.sum(m.Fee.amount-m.Fee.paid_amount), 0)).filter(m.Fee.student_id == st.id).scalar()
    passed=db.query(m.Result).filter(m.Result.marks_obtained >= m.Result.max_marks*0.4).count()
    failed=db.query(m.Result).filter(m.Result.marks_obtained < m.Result.max_marks*0.4).count()
    total_results=passed+failed
    return {"role": user.role, "counts": {"students": 1 if user.role == "student" else db.query(m.Student).count(), "teachers": db.query(m.Teacher).count() if user.role == "admin" else 0, "courses": db.query(m.Course).count(), "departments": db.query(m.Department).count() if user.role == "admin" else 0, "library_books": db.query(m.LibraryBook).count()}, "attendance": {"present": sum(a.status == "present" for a in attendance), "absent": sum(a.status == "absent" for a in attendance)}, "fees": {"collected": float(paid), "pending": float(outstanding)}, "examinations": {"passed":passed,"failed":failed,"pass_rate":round(100*passed/total_results) if total_results else 0}, "recent_activities": [{**serialize(a), "created_at": a.created_at.isoformat()} for a in activities], "my_profile": {"name": user.name, "email": user.email}}

RESOURCE = {
    "departments": (m.Department, s.DepartmentIn, "admin"), "courses": (m.Course, s.CourseIn, "admin"),
    "subjects": (m.Subject, s.SubjectIn, "admin"), "attendance": (m.Attendance, s.AttendanceIn, "teacher"),
    "fees": (m.Fee, s.FeeIn, "admin"), "examinations": (m.Examination, s.ExamIn, "admin"),
    "results": (m.Result, s.ResultIn, "teacher"), "timetable": (m.Timetable, s.TimetableIn, "admin"),
    "library/books": (m.LibraryBook, s.LibraryBookIn, "librarian"), "library/loans": (m.LibraryLoan, s.LibraryLoanIn, "librarian")
}
WRITE_ROLES = {"departments": ("super_admin", "admin"), "courses": ("super_admin", "admin", "hod"), "subjects": ("super_admin", "admin", "hod"), "attendance": ("super_admin", "admin", "hod", "teacher"), "fees": ("super_admin", "admin", "accounts"), "examinations": ("super_admin", "admin", "hod"), "results": ("super_admin", "admin", "hod", "teacher"), "timetable": ("super_admin", "admin", "hod"), "library/books": ("super_admin", "admin", "librarian"), "library/loans": ("super_admin", "admin", "librarian")}
def add_resource_routes(path: str, model: Type, schema: Type[BaseModel], writer_role: str):
    @app.get(f"/api/{path}", name=f"list_{path}")
    def listing(q: str = "", page: int = Query(1, ge=1), limit: int = Query(50, ge=1, le=200), user: m.User = Depends(get_current_user), db: Session = Depends(get_db)):
        query = db.query(model)
        if user.role == "student":
            st = db.query(m.Student).filter_by(user_id=user.id).first()
            if path in ("fees", "attendance", "results"):
                query = query.filter(model.student_id == st.id) if st else query.filter(model.id == -1)
            elif path == "timetable" and st:
                query = query.filter(model.course_id == st.course_id, model.semester == st.semester)
            elif path not in ("courses", "subjects", "examinations"):
                raise HTTPException(403, "Access denied")
        if user.role == "teacher" and path in ("fees", "departments", "courses", "teachers"):
            raise HTTPException(403, "Access denied")
        if user.role in ("accounts", "librarian") and path not in (("fees",) if user.role == "accounts" else ("library/books", "library/loans")):
            raise HTTPException(403, "Access denied")
        if q:
            searchable = [c for c in model.__table__.columns if isinstance(c.type, __import__('sqlalchemy').String)]
            if searchable:
                from sqlalchemy import or_
                query = query.filter(or_(*[c.ilike(f"%{q}%") for c in searchable]))
        total = query.count()
        rows = query.order_by(model.id.desc()).offset((page - 1) * limit).limit(limit).all()
        return {"items": [serialize(x) for x in rows], "total": total, "page": page, "pages": (total + limit - 1) // limit}
    @app.post(f"/api/{path}", name=f"create_{path}")
    def create(payload: schema, user: m.User = Depends(roles("admin", writer_role)), db: Session = Depends(get_db)):
        values = payload.model_dump()
        if path == "library/books" and (values["copies_available"] > values["copies_total"]): raise HTTPException(422, "Available copies cannot exceed total copies")
        if path == "library/loans":
            book=db.get(m.LibraryBook,values["book_id"])
            if not book or book.copies_available < 1: raise HTTPException(409,"No copies available")
            book.copies_available-=1
        if path == "attendance" and values["status"] not in ("present", "absent", "late", "excused"):
            raise HTTPException(422, "Invalid attendance status")
        if path == "fees":
            if values["amount"] <= 0 or values["paid_amount"] < 0 or values["paid_amount"] > values["amount"]:
                raise HTTPException(422, "Fee amounts are invalid")
            values["status"] = "paid" if values["paid_amount"] == values["amount"] else ("partial" if values["paid_amount"] else "pending")
            values["payment_date"] = date.today() if values["paid_amount"] else None
            values["reference"] = f"SIM-{datetime.now():%Y%m%d%H%M%S}"
        row = model(**values); db.add(row)
        log(db, user, f"Created {path.rstrip('s')} record"); db.commit(); db.refresh(row)
        return serialize(row)
    @app.put(f"/api/{path}/{{item_id}}", name=f"update_{path}")
    def update(item_id: int, payload: schema, user: m.User = Depends(roles("admin", writer_role)), db: Session = Depends(get_db)):
        row = db.get(model, item_id)
        if not row: raise HTTPException(404, "Record not found")
        values = payload.model_dump()
        if path == "fees":
            if values["amount"] <= 0 or values["paid_amount"] < 0 or values["paid_amount"] > values["amount"]: raise HTTPException(422, "Fee amounts are invalid")
            values.update(status="paid" if values["paid_amount"] == values["amount"] else ("partial" if values["paid_amount"] else "pending"), payment_date=date.today() if values["paid_amount"] else None)
        if path == "results" and (values["marks_obtained"] < 0 or values["max_marks"] <= 0 or values["marks_obtained"] > values["max_marks"]): raise HTTPException(422, "Marks must be between zero and maximum marks")
        if path == "library/books" and values["copies_available"] > values["copies_total"]: raise HTTPException(422, "Available copies cannot exceed total copies")
        for key, value in values.items(): setattr(row, key, value)
        log(db, user, f"Updated {path.rstrip('s')} record"); db.commit(); db.refresh(row)
        return serialize(row)
    @app.delete(f"/api/{path}/{{item_id}}", name=f"delete_{path}")
    def delete(item_id: int, user: m.User = Depends(roles("super_admin", "admin")), db: Session = Depends(get_db)):
        row = db.get(model, item_id)
        if not row: raise HTTPException(404, "Record not found")
        db.delete(row); log(db, user, f"Deleted {path.rstrip('s')} record"); db.commit()
        return {"ok": True}
for _path, (_model, _schema, _role) in RESOURCE.items(): add_resource_routes(_path, _model, _schema, _role)

@app.get("/api/students")
def list_students(q: str = "", page: int = 1, limit: int = 50, user: m.User = Depends(get_current_user), db: Session = Depends(get_db)):
    query = db.query(m.Student, m.User.name, m.User.email, m.Course.name.label("course_name")).join(m.User, m.Student.user_id == m.User.id, isouter=True).join(m.Course, m.Student.course_id == m.Course.id, isouter=True)
    if user.role == "student": query = query.filter(m.Student.user_id == user.id)
    if q: query = query.filter((m.Student.registration_no.ilike(f"%{q}%")) | (m.User.name.ilike(f"%{q}%")) | (m.User.email.ilike(f"%{q}%")))
    total = query.count(); rows = query.offset((max(1,page)-1)*limit).limit(min(limit,200)).all()
    return {"items": [{**serialize(r[0]), "name": r.name, "email": r.email, "course_name": r.course_name} for r in rows], "total": total, "page": page, "pages": (total+limit-1)//limit}

@app.post("/api/students")
def create_student(data: s.StudentIn, user: m.User = Depends(roles("admin")), db: Session = Depends(get_db)):
    if db.query(m.User).filter(m.User.email == data.email).first() or db.query(m.Student).filter(m.Student.registration_no == data.registration_no).first(): raise HTTPException(409, "Email or registration number already exists")
    u = m.User(name=data.name, email=data.email, password_hash=pwd.hash(data.password), role="student"); db.add(u); db.flush()
    student = m.Student(user_id=u.id, **data.model_dump(exclude={"name","email","password"})); db.add(student); log(db,user,"Added student"); db.commit(); db.refresh(student)
    return {**serialize(student), "name": u.name, "email": u.email}

@app.put("/api/students/{student_id}")
def update_student(student_id: int, data: s.StudentUpdate, user: m.User = Depends(roles("admin")), db: Session = Depends(get_db)):
    st = db.get(m.Student, student_id)
    if not st: raise HTTPException(404,"Student not found")
    for k,v in data.model_dump(exclude={"name","email"}).items(): setattr(st,k,v)
    if st.user: st.user.name=data.name; st.user.email=data.email
    log(db,user,"Updated student profile"); db.commit(); return {**serialize(st), "name": data.name, "email": data.email}

@app.delete("/api/students/{student_id}")
def delete_student(student_id: int, user: m.User = Depends(roles("admin")), db: Session = Depends(get_db)):
    st=db.get(m.Student,student_id)
    if not st: raise HTTPException(404,"Student not found")
    linked=st.user; db.delete(st); db.flush()
    if linked: db.delete(linked)
    log(db,user,"Deleted student"); db.commit(); return {"ok":True}

@app.get("/api/teachers")
def list_teachers(q: str="", user: m.User=Depends(get_current_user), db: Session=Depends(get_db)):
    query=db.query(m.Teacher,m.User.name,m.User.email).join(m.User,m.Teacher.user_id==m.User.id,isouter=True)
    return {"items":[{**serialize(t),"name":n,"email":e} for t,n,e in query.all() if not q or q.lower() in ((n or "")+(e or "")+t.employee_id).lower()],"total":query.count()}

@app.post("/api/teachers")
def create_teacher(data:s.TeacherIn,user:m.User=Depends(roles("admin")),db:Session=Depends(get_db)):
    if db.query(m.User).filter(m.User.email==data.email).first() or db.query(m.Teacher).filter(m.Teacher.employee_id==data.employee_id).first(): raise HTTPException(409,"Email or employee ID already exists")
    u=m.User(name=data.name,email=data.email,password_hash=pwd.hash(data.password),role="teacher");db.add(u);db.flush()
    t=m.Teacher(user_id=u.id,**data.model_dump(exclude={"name","email","password"}));db.add(t);log(db,user,"Added teacher");db.commit();db.refresh(t)
    return {**serialize(t),"name":u.name,"email":u.email}

@app.put("/api/teachers/{teacher_id}")
def update_teacher(teacher_id:int,data:s.TeacherUpdate,user:m.User=Depends(roles("admin")),db:Session=Depends(get_db)):
    t=db.get(m.Teacher,teacher_id)
    if not t: raise HTTPException(404,"Teacher not found")
    for k,v in data.model_dump(exclude={"name","email"}).items(): setattr(t,k,v)
    if t.user: t.user.name=data.name; t.user.email=data.email
    log(db,user,"Updated teacher profile");db.commit();return {**serialize(t),"name":data.name,"email":data.email}

@app.delete("/api/teachers/{teacher_id}")
def delete_teacher(teacher_id:int,user:m.User=Depends(roles("admin")),db:Session=Depends(get_db)):
    t=db.get(m.Teacher,teacher_id)
    if not t: raise HTTPException(404,"Teacher not found")
    linked=t.user;db.delete(t);db.flush()
    if linked: db.delete(linked)
    log(db,user,"Deleted teacher");db.commit();return {"ok":True}

@app.get("/api/search")
def global_search(q:str=Query(min_length=1),user:m.User=Depends(get_current_user),db:Session=Depends(get_db)):
    students=list_students(q=q,page=1,limit=10,user=user,db=db)["items"] if user.role!="teacher" else []
    courses=[serialize(x) for x in db.query(m.Course).filter((m.Course.name.ilike(f"%{q}%"))|(m.Course.code.ilike(f"%{q}%"))).limit(5)]
    return {"students":students,"courses":courses}

@app.get("/api/exports/students.xlsx")
def export_students(user:m.User=Depends(roles("admin","teacher")),db:Session=Depends(get_db)):
    from openpyxl import Workbook
    from io import BytesIO
    wb=Workbook();ws=wb.active;ws.title="Students";ws.append(["Registration","Name","Email","Course","Semester","Phone"])
    for st,u,c in db.query(m.Student,m.User,m.Course).join(m.User,m.Student.user_id==m.User.id,isouter=True).join(m.Course,m.Student.course_id==m.Course.id,isouter=True): ws.append([st.registration_no,u.name if u else "",u.email if u else "",c.name if c else "",st.semester,st.phone])
    out=BytesIO();wb.save(out);out.seek(0)
    return StreamingResponse(out,media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",headers={"Content-Disposition":"attachment; filename=students.xlsx"})

@app.post("/api/students/{student_id}/photo")
async def upload_photo(student_id:int,file:UploadFile=File(...),user:m.User=Depends(roles("admin")),db:Session=Depends(get_db)):
    if file.content_type not in {"image/jpeg","image/png","image/webp"}: raise HTTPException(415,"Use JPG, PNG or WebP")
    content=await file.read(4_000_001)
    if len(content)>4_000_000: raise HTTPException(413,"Maximum image size is 4 MB")
    st=db.get(m.Student,student_id)
    if not st: raise HTTPException(404,"Student not found")
    os.makedirs("uploads",exist_ok=True); ext={"image/jpeg":"jpg","image/png":"png","image/webp":"webp"}[file.content_type]
    name=f"student-{student_id}.{ext}";open(os.path.join("uploads",name),"wb").write(content);st.photo_url=f"/uploads/{name}";db.commit();return {"photo_url":st.photo_url}

@app.get("/api/reports/marksheet/{student_id}")
def marksheet(student_id:int,user:m.User=Depends(get_current_user),db:Session=Depends(get_db)):
    if user.role=="student" and not db.query(m.Student).filter_by(id=student_id,user_id=user.id).first(): raise HTTPException(403,"Access denied")
    student=db.get(m.Student,student_id)
    if not student: raise HTTPException(404,"Student not found")
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    from io import BytesIO
    output=BytesIO(); c=canvas.Canvas(output,pagesize=A4); c.setFont("Helvetica-Bold",20);c.drawString(60,780,"CampusOS — Student Marksheet")
    c.setFont("Helvetica",12);c.drawString(60,745,f"Registration: {student.registration_no}");c.drawString(60,725,f"Semester: {student.semester}")
    y=680
    for result,subject,exam in db.query(m.Result,m.Subject,m.Examination).join(m.Subject,m.Result.subject_id==m.Subject.id).join(m.Examination,m.Result.examination_id==m.Examination.id).filter(m.Result.student_id==student_id):
        c.drawString(60,y,f"{exam.name} — {subject.name}: {result.marks_obtained}/{result.max_marks}");y-=22
    c.save();output.seek(0);return StreamingResponse(output,media_type="application/pdf",headers={"Content-Disposition":f"attachment; filename=marksheet-{student.registration_no}.pdf"})

@app.get("/api/notifications")
def notifications(user:m.User=Depends(get_current_user),db:Session=Depends(get_db)):
    rows=db.query(m.Activity).order_by(m.Activity.created_at.desc()).limit(10)
    return [{"id":r.id,"message":r.action,"created_at":r.created_at.isoformat()} for r in rows]
