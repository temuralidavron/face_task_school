from django.db import models
from django.utils import timezone


class HemisStatus(models.TextChoices):
    ACTIVE = "active", "active"
    REMOVED = "removed", "removed"


class ProfileType(models.TextChoices):
    STUDENT = "STUDENT", "student"
    TEACHER = "TEACHER", "teacher"
    EMPLOYEE = "EMPLOYEE", "employee"
    ADMIN = "ADMIN", "admin"


class RtspUrlFormat(models.TextChoices):
    FORMAT_1 = "FORMAT_1", "format_1"
    FORMAT_2 = "FORMAT_2", "format_2"
    FORMAT_3 = "FORMAT_3", "format_3"


class NullableTimestampsModel(models.Model):
    created_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True


class Classifier(NullableTimestampsModel):
    id = models.BigAutoField(primary_key=True)
    hemis_id = models.BigIntegerField(null=True, blank=True)
    name = models.CharField(max_length=255, null=True, blank=True)
    classifier = models.CharField(max_length=255, null=True, blank=True)
    version = models.IntegerField(null=True, blank=True)

    class Meta:
        db_table = "classifier"


class Reference(NullableTimestampsModel):
    id = models.BigAutoField(primary_key=True)
    hemis_id = models.CharField(max_length=255, null=True, blank=True)
    code = models.CharField(max_length=255, null=True, blank=True)
    name = models.CharField(max_length=255, null=True, blank=True)
    parent = models.CharField(max_length=255, null=True, blank=True)
    active = models.BooleanField(null=True, blank=True)
    extra_data = models.JSONField(null=True, blank=True)
    classifier = models.ForeignKey(
        Classifier,
        on_delete=models.PROTECT,
        db_column="classifier_id",
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        db_table = "reference"


class University(NullableTimestampsModel):
    id = models.BigAutoField(primary_key=True)
    name = models.CharField(max_length=255, null=True, blank=True)
    api_key = models.CharField(max_length=255, null=True, blank=True)
    api_url = models.CharField(max_length=255, null=True, blank=True)
    logo = models.CharField(max_length=255, null=True, blank=True)
    location = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        db_table = "university"


class Building(NullableTimestampsModel):
    id = models.BigAutoField(primary_key=True)
    hemis_id = models.BigIntegerField(null=True, blank=True)
    name = models.CharField(max_length=255, null=True, blank=True)
    is_active = models.BooleanField(null=True, blank=True)
    camera_count = models.IntegerField(null=True, blank=True)
    active_camera_count = models.IntegerField(null=True, blank=True)
    person_count = models.IntegerField(null=True, blank=True)
    active_person_count = models.IntegerField(null=True, blank=True)
    max_floor_count = models.IntegerField(null=True, blank=True)
    min_floor_count = models.IntegerField(null=True, blank=True)
    university = models.ForeignKey(
        University,
        on_delete=models.PROTECT,
        db_column="university_id",
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        db_table = "building"


class Department(NullableTimestampsModel):
    id = models.BigAutoField(primary_key=True)
    hemis_id = models.BigIntegerField(null=True, blank=True)
    name = models.CharField(max_length=255, null=True, blank=True)
    code = models.CharField(max_length=255, null=True, blank=True)
    parent = models.BigIntegerField(null=True, blank=True)
    active = models.BooleanField(null=True, blank=True)
    locality_type = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="localityType_id",
        null=True,
        blank=True,
        related_name="+",
    )
    structure_type = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="structureType_id",
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        db_table = "department"


class Employee(NullableTimestampsModel):
    id = models.BigAutoField(primary_key=True)
    hemis_id = models.BigIntegerField(null=True, blank=True)
    full_name = models.CharField(max_length=255, null=True, blank=True)
    first_name = models.CharField(max_length=255, null=True, blank=True)
    second_name = models.CharField(max_length=255, null=True, blank=True)
    third_name = models.CharField(max_length=255, null=True, blank=True)
    short_name = models.CharField(max_length=255, null=True, blank=True)
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        db_column="department_id",
        null=True,
        blank=True,
        related_name="+",
    )
    faculty = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        db_column="faculty_id",
        null=True,
        blank=True,
        related_name="+",
    )
    academic_degree = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="academicDegree_id",
        null=True,
        blank=True,
        related_name="+",
    )
    academic_rank = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="academicRank_id",
        null=True,
        blank=True,
        related_name="+",
    )
    employee_status = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="employeeStatus_id",
        null=True,
        blank=True,
        related_name="+",
    )
    employee_type = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="employeeType_id",
        null=True,
        blank=True,
        related_name="+",
    )
    employment_form = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="employmentForm_id",
        null=True,
        blank=True,
        related_name="+",
    )
    employment_staff = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="employmentStaff_id",
        null=True,
        blank=True,
        related_name="+",
    )
    staff_position = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="staffPosition_id",
        null=True,
        blank=True,
        related_name="+",
    )
    birth_date = models.BigIntegerField(null=True, blank=True)
    contract_date = models.BigIntegerField(null=True, blank=True)
    contract_number = models.CharField(max_length=255, null=True, blank=True)
    decree_date = models.BigIntegerField(null=True, blank=True)
    decree_number = models.CharField(max_length=255, null=True, blank=True)
    employee_id_number = models.CharField(max_length=255, null=True, blank=True)
    gender = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="gender_id",
        null=True,
        blank=True,
        related_name="+",
    )
    hash = models.CharField(max_length=255, null=True, blank=True)
    image = models.CharField(max_length=255, null=True, blank=True)
    meta_id = models.BigIntegerField(null=True, blank=True)
    speciality = models.CharField(max_length=255, null=True, blank=True)
    year_of_enter = models.BigIntegerField(null=True, blank=True)
    hemis_status = models.CharField(max_length=16, choices=HemisStatus.choices)

    class Meta:
        db_table = "employee"


class Camera(NullableTimestampsModel):
    id = models.AutoField(primary_key=True)
    name = models.TextField()
    ip_address = models.TextField()
    username = models.TextField()
    password = models.TextField()
    rtsp_url_format = models.CharField(
        max_length=16,
        choices=RtspUrlFormat.choices,
        null=True,
        blank=True,
    )
    camera_number = models.TextField(null=True, blank=True)
    stream_quality = models.IntegerField(null=True, blank=True)
    owner_id = models.IntegerField(null=True, blank=True)
    port = models.IntegerField(null=True, blank=True)
    path = models.TextField(null=True, blank=True)
    channel = models.IntegerField(null=True, blank=True)
    is_main_stream = models.BooleanField(null=True, blank=True)
    skud_device_id = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        unique=True,
    )

    class Meta:
        db_table = "cameras"


class LegacyUser(NullableTimestampsModel):
    id = models.AutoField(primary_key=True)
    username = models.TextField(unique=True)
    email = models.TextField(null=True, blank=True, unique=True)
    hashed_password = models.TextField()
    is_active = models.BooleanField(null=True, blank=True)
    is_verified = models.BooleanField(null=True, blank=True)
    last_login = models.DateTimeField(null=True, blank=True)
    password_last_updated = models.DateTimeField(null=True, blank=True)
    failed_login_attempts = models.IntegerField(null=True, blank=True)
    is_deleted = models.BooleanField(null=True, blank=True)
    image_verified = models.BooleanField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    profile_type = models.CharField(max_length=16, choices=ProfileType.choices)
    employee = models.OneToOneField(
        Employee,
        on_delete=models.PROTECT,
        db_column="employee_id",
        null=True,
        blank=True,
        related_name="+",
    )
    student = models.OneToOneField(
        "Student",
        on_delete=models.PROTECT,
        db_column="student_id",
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        db_table = "users"

    @property
    def full_name(self) -> str:
        if self.student and self.student.full_name:
            return self.student.full_name
        if self.employee and self.employee.full_name:
            return self.employee.full_name
        return self.username


class Auditorium(NullableTimestampsModel):
    id = models.BigAutoField(primary_key=True)
    hemis_id = models.BigIntegerField(null=True, blank=True)
    building = models.ForeignKey(
        Building,
        on_delete=models.PROTECT,
        db_column="building_id",
        null=True,
        blank=True,
        related_name="+",
    )
    code = models.CharField(max_length=255, null=True, blank=True)
    name = models.CharField(max_length=255, null=True, blank=True)
    auditorium_type = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="auditoriumType_id",
        null=True,
        blank=True,
        related_name="+",
    )
    volume = models.IntegerField(null=True, blank=True)
    floor = models.IntegerField(null=True, blank=True)
    is_active = models.BooleanField(null=True, blank=True)
    camera_count = models.IntegerField(null=True, blank=True)
    active_camera_count = models.IntegerField(null=True, blank=True)
    person_count = models.IntegerField(null=True, blank=True)
    active_person_count = models.IntegerField(null=True, blank=True)
    hemis_status = models.CharField(max_length=16, choices=HemisStatus.choices)

    class Meta:
        db_table = "auditorium"


class AuditoriumCamera(models.Model):
    auditorium = models.ForeignKey(
        Auditorium,
        on_delete=models.RESTRICT,
        db_column="auditorium_id",
        related_name="+",
    )
    camera = models.ForeignKey(
        Camera,
        on_delete=models.RESTRICT,
        db_column="camera_id",
        related_name="+",
    )
    pk = models.CompositePrimaryKey("auditorium", "camera")

    class Meta:
        db_table = "auditorium_camera"


class CameraRoi(models.Model):
    id = models.AutoField(primary_key=True)
    camera = models.OneToOneField(
        Camera,
        on_delete=models.CASCADE,
        db_column="camera_id",
        related_name="+",
    )
    image_url = models.TextField(null=True, blank=True)
    roi_x = models.IntegerField()
    roi_y = models.IntegerField()
    roi_width = models.IntegerField()
    roi_height = models.IntegerField()
    frame_width = models.IntegerField(null=True, blank=True)
    frame_height = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)
    updated_by = models.ForeignKey(
        LegacyUser,
        on_delete=models.SET_NULL,
        db_column="updated_by_id",
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        db_table = "camera_rois"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(frame_height__isnull=True)
                | models.Q(frame_height__gt=0),
                name="chk_frame_height_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(frame_width__isnull=True)
                | models.Q(frame_width__gt=0),
                name="chk_frame_width_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(roi_height__gt=0),
                name="chk_roi_height_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(roi_width__gt=0),
                name="chk_roi_width_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(roi_x__gte=0),
                name="chk_roi_x_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(roi_y__gte=0),
                name="chk_roi_y_positive",
            ),
        ]


class StudentGroup(NullableTimestampsModel):
    id = models.BigAutoField(primary_key=True)
    hemis_id = models.BigIntegerField(null=True, blank=True)
    name = models.CharField(max_length=255, null=True, blank=True)
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        db_column="department_id",
        null=True,
        blank=True,
        related_name="+",
    )
    specialty = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="specialty_id",
        null=True,
        blank=True,
        related_name="+",
    )
    tutor = models.ForeignKey(
        Employee,
        on_delete=models.PROTECT,
        db_column="tutor_id",
        null=True,
        blank=True,
        related_name="+",
    )
    hemis_status = models.CharField(max_length=16, choices=HemisStatus.choices)

    class Meta:
        db_table = "group"


class Student(NullableTimestampsModel):
    id = models.BigAutoField(primary_key=True)
    hemis_id = models.BigIntegerField(null=True, blank=True)
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        db_column="department_id",
        null=True,
        blank=True,
        related_name="+",
    )
    group = models.ForeignKey(
        StudentGroup,
        on_delete=models.PROTECT,
        db_column="group_id",
        null=True,
        blank=True,
        related_name="+",
    )
    semester = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="semester_id",
        null=True,
        blank=True,
        related_name="+",
    )
    specialty = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="specialty_id",
        null=True,
        blank=True,
        related_name="+",
    )
    university = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="university_id",
        null=True,
        blank=True,
        related_name="+",
    )
    curriculum_id = models.BigIntegerField(null=True, blank=True)
    full_name = models.CharField(max_length=255, null=True, blank=True)
    accommodation = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="accommodation_id",
        null=True,
        blank=True,
        related_name="+",
    )
    avg_gpa = models.FloatField(null=True, blank=True)
    avg_grade = models.FloatField(null=True, blank=True)
    birth_date = models.BigIntegerField(null=True, blank=True)
    citizenship = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="citizenship_id",
        null=True,
        blank=True,
        related_name="+",
    )
    current_district = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="currentDistrict_id",
        null=True,
        blank=True,
        related_name="+",
    )
    current_province = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="currentProvince_id",
        null=True,
        blank=True,
        related_name="+",
    )
    current_terrain = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="currentTerrain_id",
        null=True,
        blank=True,
        related_name="+",
    )
    education_form = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="educationForm_id",
        null=True,
        blank=True,
        related_name="+",
    )
    education_type = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="educationType_id",
        null=True,
        blank=True,
        related_name="+",
    )
    education_year = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="educationYear_id",
        null=True,
        blank=True,
        related_name="+",
    )
    gender = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="gender_id",
        null=True,
        blank=True,
        related_name="+",
    )
    level = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="level_id",
        null=True,
        blank=True,
        related_name="+",
    )
    payment_form = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="paymentForm_id",
        null=True,
        blank=True,
        related_name="+",
    )
    province = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="province_id",
        null=True,
        blank=True,
        related_name="+",
    )
    social_category = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="socialCategory_id",
        null=True,
        blank=True,
        related_name="+",
    )
    student_status = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="studentStatus_id",
        null=True,
        blank=True,
        related_name="+",
    )
    student_type = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="studentType_id",
        null=True,
        blank=True,
        related_name="+",
    )
    student_id_number = models.CharField(max_length=255, null=True, blank=True)
    terrain = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="terrain_id",
        null=True,
        blank=True,
        related_name="+",
    )
    country = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="country_id",
        null=True,
        blank=True,
        related_name="+",
    )
    district = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="district_id",
        null=True,
        blank=True,
        related_name="+",
    )
    first_name = models.CharField(max_length=255, null=True, blank=True)
    second_name = models.CharField(max_length=255, null=True, blank=True)
    third_name = models.CharField(max_length=255, null=True, blank=True)
    short_name = models.CharField(max_length=255, null=True, blank=True)
    hash = models.CharField(max_length=255, null=True, blank=True)
    image = models.CharField(max_length=255, null=True, blank=True)
    is_graduate = models.BooleanField(null=True, blank=True)
    other = models.CharField(max_length=255, null=True, blank=True)
    roommate_count = models.BigIntegerField(null=True, blank=True)
    total_acload = models.BigIntegerField(null=True, blank=True)
    total_credit = models.BigIntegerField(null=True, blank=True)
    validate_url = models.CharField(max_length=255, null=True, blank=True)
    year_of_enter = models.BigIntegerField(null=True, blank=True)
    hemis_status = models.CharField(max_length=16, choices=HemisStatus.choices)

    class Meta:
        db_table = "student"


class Subject(NullableTimestampsModel):
    id = models.BigAutoField(primary_key=True)
    hemis_id = models.BigIntegerField(null=True, blank=True)
    code = models.CharField(max_length=255, null=True, blank=True)
    name = models.CharField(max_length=255, null=True, blank=True)
    active = models.BooleanField(null=True, blank=True)
    education_type = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="educationType_id",
        null=True,
        blank=True,
        related_name="+",
    )
    subject_group = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="subjectGroup_id",
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        db_table = "subject"


class Schedule(NullableTimestampsModel):
    id = models.BigAutoField(primary_key=True)
    hemis_id = models.BigIntegerField(null=True, blank=True)
    lesson_pair = models.JSONField(db_column="lessonPair", null=True, blank=True)
    lesson_date = models.BigIntegerField(null=True, blank=True)
    auditorium = models.ForeignKey(
        Auditorium,
        on_delete=models.PROTECT,
        db_column="auditorium_id",
        null=True,
        blank=True,
        related_name="+",
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        db_column="department_id",
        null=True,
        blank=True,
        related_name="+",
    )
    employee = models.ForeignKey(
        Employee,
        on_delete=models.PROTECT,
        db_column="employee_id",
        null=True,
        blank=True,
        related_name="+",
    )
    faculty = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        db_column="faculty_id",
        null=True,
        blank=True,
        related_name="+",
    )
    group = models.ForeignKey(
        StudentGroup,
        on_delete=models.PROTECT,
        db_column="group_id",
        null=True,
        blank=True,
        related_name="+",
    )
    semester = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="semester_id",
        null=True,
        blank=True,
        related_name="+",
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.PROTECT,
        db_column="subject_id",
        null=True,
        blank=True,
        related_name="+",
    )
    training_type = models.ForeignKey(
        Reference,
        on_delete=models.PROTECT,
        db_column="trainingType_id",
        null=True,
        blank=True,
        related_name="+",
    )
    hemis_status = models.CharField(max_length=16, choices=HemisStatus.choices)

    class Meta:
        db_table = "schedule"


class AiAttendance(NullableTimestampsModel):
    id = models.BigAutoField(primary_key=True)
    image = models.CharField(max_length=255, null=True, blank=True)
    image_base64 = models.TextField(null=True, blank=True)
    student = models.ForeignKey(
        Student,
        on_delete=models.PROTECT,
        db_column="student_id",
        null=True,
        blank=True,
        related_name="+",
    )
    schedule = models.ForeignKey(
        Schedule,
        on_delete=models.PROTECT,
        db_column="schedule_id",
        null=True,
        blank=True,
        related_name="+",
    )
    arrived_time = models.BigIntegerField(null=True, blank=True)
    lesson_time = models.BigIntegerField(null=True, blank=True)
    lesson_date = models.BigIntegerField(null=True, blank=True)
    is_late = models.BooleanField(null=True, blank=True)
    requested = models.BooleanField(null=True, blank=True)

    class Meta:
        db_table = "ai_attendance"


class AiAttendanceEmployee(NullableTimestampsModel):
    id = models.BigAutoField(primary_key=True)
    image = models.CharField(max_length=255, null=True, blank=True)
    employee = models.ForeignKey(
        Employee,
        on_delete=models.PROTECT,
        db_column="employee_id",
        null=True,
        blank=True,
        related_name="+",
    )
    schedule = models.ForeignKey(
        Schedule,
        on_delete=models.PROTECT,
        db_column="schedule_id",
        null=True,
        blank=True,
        related_name="+",
    )
    arrived_time = models.BigIntegerField(null=True, blank=True)
    lesson_time = models.BigIntegerField(null=True, blank=True)
    lesson_date = models.BigIntegerField(null=True, blank=True)
    is_late = models.BooleanField(null=True, blank=True)

    class Meta:
        db_table = "ai_attendance_employee"


class AiAttendanceFinal(NullableTimestampsModel):
    id = models.BigAutoField(primary_key=True)
    ai_attendance = models.OneToOneField(
        AiAttendance,
        on_delete=models.PROTECT,
        db_column="ai_attendance_id",
        null=True,
        blank=True,
        related_name="+",
    )
    image = models.CharField(max_length=256, null=True, blank=True)
    image_base64 = models.TextField(null=True, blank=True)
    schedule = models.ForeignKey(
        Schedule,
        on_delete=models.PROTECT,
        db_column="schedule_id",
        related_name="+",
    )
    student = models.ForeignKey(
        Student,
        on_delete=models.PROTECT,
        db_column="student_id",
        related_name="+",
    )
    camera_id = models.BigIntegerField(null=True, blank=True)
    lesson_date = models.BigIntegerField(null=True, blank=True)
    timestamp = models.BigIntegerField(db_column="timestamp", null=True, blank=True)
    similarity = models.FloatField(null=True, blank=True)
    status = models.CharField(max_length=16, null=True, blank=True)
    source = models.CharField(max_length=16, null=True, blank=True)
    needs_review = models.BooleanField(null=True, blank=True)
    confirmed_by = models.BigIntegerField(null=True, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "ai_attendance_final"


class Attendance(NullableTimestampsModel):
    id = models.BigAutoField(primary_key=True)
    hemis_id = models.BigIntegerField(null=True, blank=True)
    student = models.ForeignKey(
        Student,
        on_delete=models.PROTECT,
        db_column="student_id",
        null=True,
        blank=True,
        related_name="+",
    )
    schedule = models.ForeignKey(
        Schedule,
        on_delete=models.PROTECT,
        db_column="schedule_id",
        null=True,
        blank=True,
        related_name="+",
    )
    absent_off = models.IntegerField(null=True, blank=True)
    absent_on = models.IntegerField(null=True, blank=True)
    lesson_date = models.IntegerField(null=True, blank=True)

    class Meta:
        db_table = "attendance"


class FaceData(NullableTimestampsModel):
    id = models.BigAutoField(primary_key=True)
    student = models.ForeignKey(
        Student,
        on_delete=models.PROTECT,
        db_column="student_id",
        null=True,
        blank=True,
        related_name="+",
    )
    employee = models.ForeignKey(
        Employee,
        on_delete=models.PROTECT,
        db_column="employee_id",
        null=True,
        blank=True,
        related_name="+",
    )
    image = models.CharField(max_length=255)
    embedding = models.JSONField(null=True, blank=True)
    new_embedding = models.JSONField(null=True, blank=True)
    arcface_embedding = models.JSONField(null=True, blank=True)

    class Meta:
        db_table = "face_data"


class SmartCamera(NullableTimestampsModel):
    id = models.AutoField(primary_key=True)
    name = models.TextField()
    device_id = models.TextField(unique=True)
    device_mac = models.TextField(unique=True)
    lib_platform_version = models.TextField(null=True, blank=True)
    software_version = models.TextField(null=True, blank=True)
    lib_ai_version = models.TextField(null=True, blank=True)
    device_ip = models.TextField(null=True, blank=True)
    time_stamp = models.TextField(null=True, blank=True)
    rtsp_url_format = models.CharField(
        max_length=16,
        choices=RtspUrlFormat.choices,
        null=True,
        blank=True,
    )
    hearbeat = models.TextField(null=True, blank=True)
    login = models.TextField()
    password = models.TextField()
    auditorium = models.ForeignKey(
        Auditorium,
        on_delete=models.PROTECT,
        db_column="auditorium_id",
        related_name="+",
    )
    device_name = models.TextField(null=True, blank=True)
    device_lan = models.TextField(null=True, blank=True)
    device_lon = models.TextField(null=True, blank=True)
    distance = models.FloatField(null=True, blank=True)
    port = models.IntegerField(null=True, blank=True)
    path = models.TextField(null=True, blank=True)
    channel = models.IntegerField(null=True, blank=True)
    is_main_stream = models.BooleanField(null=True, blank=True)

    class Meta:
        db_table = "smart_cameras"


class Permission(NullableTimestampsModel):
    id = models.AutoField(primary_key=True)
    name = models.TextField()
    source = models.TextField()
    description = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "permissions"


class Role(NullableTimestampsModel):
    id = models.AutoField(primary_key=True)
    name = models.TextField()
    color = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "roles"


class RolePermission(models.Model):
    role = models.ForeignKey(
        Role,
        on_delete=models.PROTECT,
        db_column="role_id",
        related_name="+",
    )
    permission = models.ForeignKey(
        Permission,
        on_delete=models.PROTECT,
        db_column="permission_id",
        related_name="+",
    )
    pk = models.CompositePrimaryKey("role", "permission")

    class Meta:
        db_table = "role_permissions"


class Support(models.Model):
    id = models.AutoField(primary_key=True)
    title = models.TextField()
    description = models.TextField(null=True, blank=True)
    status = models.IntegerField()
    image = models.TextField(null=True, blank=True)
    user = models.ForeignKey(
        LegacyUser,
        on_delete=models.PROTECT,
        db_column="user_id",
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        db_table = "supports"


class UserPermission(models.Model):
    user = models.ForeignKey(
        LegacyUser,
        on_delete=models.PROTECT,
        db_column="user_id",
        related_name="+",
    )
    permission = models.ForeignKey(
        Permission,
        on_delete=models.PROTECT,
        db_column="permission_id",
        related_name="+",
    )
    pk = models.CompositePrimaryKey("user", "permission")

    class Meta:
        db_table = "user_permissions"


class UserRole(models.Model):
    user = models.ForeignKey(
        LegacyUser,
        on_delete=models.PROTECT,
        db_column="user_id",
        related_name="+",
    )
    role = models.ForeignKey(
        Role,
        on_delete=models.PROTECT,
        db_column="role_id",
        related_name="+",
    )
    pk = models.CompositePrimaryKey("user", "role")

    class Meta:
        db_table = "user_roles"


class UserRoleScope(models.Model):
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(
        LegacyUser,
        on_delete=models.CASCADE,
        db_column="user_id",
        related_name="+",
    )
    role = models.ForeignKey(
        Role,
        on_delete=models.RESTRICT,
        db_column="role_id",
        related_name="+",
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.CASCADE,
        db_column="department_id",
        null=True,
        blank=True,
        related_name="+",
    )
    speciality = models.ForeignKey(
        Reference,
        on_delete=models.CASCADE,
        db_column="speciality_id",
        null=True,
        blank=True,
        related_name="+",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "user_role_scopes"

# Create your models here.
