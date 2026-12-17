from datetime import date as DateType
from pydantic import BaseModel, ConfigDict, Field

class LoginIn(BaseModel):
    email: str
    password: str

class UserOut(BaseModel):
    id: int
    name: str
    email: str
    role: str
    model_config = ConfigDict(from_attributes=True)

class StudentIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str
    password: str = Field(min_length=8)
    registration_no: str
    course_id: int | None = None
    semester: int = Field(ge=1, le=12)
    phone: str = ""
    guardian_name: str = ""

class StudentUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str
    registration_no: str
    course_id: int | None = None
    semester: int = Field(ge=1, le=12)
    phone: str = ""
    guardian_name: str = ""

class TeacherIn(BaseModel):
    name: str
    email: str
    password: str = Field(min_length=8)
    employee_id: str
    department_id: int | None = None
    subject: str = ""
    phone: str = ""

class TeacherUpdate(BaseModel):
    name: str
    email: str
    employee_id: str
    department_id: int | None = None
    subject: str = ""
    phone: str = ""

class DepartmentIn(BaseModel):
    name: str
    code: str
    description: str = ""

class CourseIn(BaseModel):
    name: str
    code: str
    department_id: int
    duration_semesters: int = 6
    fee_per_semester: float = 0

class SubjectIn(BaseModel):
    name: str
    code: str
    course_id: int
    semester: int
    teacher_id: int | None = None

class AttendanceIn(BaseModel):
    student_id: int
    subject_id: int | None = None
    date: DateType = Field(default_factory=DateType.today)
    status: str = "present"

class FeeIn(BaseModel):
    student_id: int
    semester: int
    amount: float
    paid_amount: float = 0

class ExamIn(BaseModel):
    name: str
    course_id: int
    semester: int
    exam_date: DateType | None = None

class ResultIn(BaseModel):
    examination_id: int
    student_id: int
    subject_id: int
    marks_obtained: float
    max_marks: float = 100

class TimetableIn(BaseModel):
    course_id: int
    semester: int
    subject_id: int
    teacher_id: int
    weekday: str
    start_time: str
    end_time: str

class LibraryBookIn(BaseModel):
    title: str
    author: str = ""
    isbn: str
    copies_total: int = Field(ge=0)
    copies_available: int = Field(ge=0)

class LibraryLoanIn(BaseModel):
    book_id: int
    student_id: int
    due_at: DateType
