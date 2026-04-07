# Face DB arxitekturasi va model bog'lanishlari

Bu hujjat `legacy_data/models.py` ichidagi barcha Django model/tables arxitekturasi, ularning maqsadi, vazifasi, bog'lanishlari va tizimdagi data-flow mantiqini tushuntiradi.

## 1. Tizim nimaga xizmat qiladi?

Ushbu baza asosan 5 ta katta yo'nalishni birlashtiradi:

| Yo'nalish | Maqsad |
| --- | --- |
| Tashkiliy tuzilma | Universitet, bino, kafedra/bo'lim, auditoriya va guruh strukturasini saqlash |
| HEMIS / reference ma'lumotlar | Tizimdagi klassifikator va lookup ma'lumotlarni markazlashtirish |
| O'quv jarayoni | Talaba, xodim/o'qituvchi, fan, dars jadvali va akademik kontekstni yuritish |
| Face recognition attendance | Kamera, ROI, yuz embedding, AI topgan davomat va final tasdiqlangan davomatni saqlash |
| Auth / RBAC / Support | Foydalanuvchi akkauntlari, rollar, ruxsatlar, scope va support murojaatlarini boshqarish |

## 2. Umumiy arxitektura

Tizimni soddalashtirilgan holda quyidagicha o'qish mumkin:

```mermaid
flowchart TD
    HEMIS[HEMIS / tashqi ma'lumotlar] --> REF[Classifier + Reference]
    HEMIS --> ORG[University + Building + Department + Auditorium]
    HEMIS --> EDU[StudentGroup + Student + Employee + Subject + Schedule]

    ORG --> CAM[Camera + SmartCamera + AuditoriumCamera + CameraRoi]
    EDU --> FACE[FaceData]
    CAM --> AI[AiAttendance / AiAttendanceEmployee]
    EDU --> AI
    AI --> FINAL[AiAttendanceFinal]
    EDU --> ATT[Attendance]

    EDU --> USERS[LegacyUser]
    USERS --> RBAC[Role + Permission + UserRole + UserPermission + RolePermission + UserRoleScope]
    USERS --> SUPPORT[Support]
```

## 3. Domenlar bo'yicha model xaritasi

### 3.1. HEMIS va lookup/reference domeni

Bu qatlam tizimdagi ko'p tanlanadigan lug'at qiymatlarini saqlaydi.

```mermaid
erDiagram
    CLASSIFIER ||--o{ REFERENCE : "classifier_id"
```

| Model | DB table | Vazifasi | Asosiy bog'lanishlar |
| --- | --- | --- | --- |
| `Classifier` | `classifier` | Reference qiymatlarini guruhlash/kategoriyalash. Masalan, gender, education type, status kabi klassifikatorlar shu yerda turlanadi. | `Reference.classifier -> Classifier` |
| `Reference` | `reference` | Ko'p modellar ishlatadigan universal lookup jadvali. Student, Employee, Department, Subject, Schedule, Auditorium kabi ko'p joylarda enumga o'xshash ma'lumot sifatida ishlatiladi. | `classifier -> Classifier`, boshqa modellar ko'p FK bilan shu jadvalga ulanadi |

Muhim eslatma: `Reference.parent` oddiy `CharField`, ya'ni hozir self-FK emas. Bu parent-child daraxt HEMISdagi tashqi kod bilan yuritilayotgan bo'lishi mumkin.

### 3.2. Tashkiliy struktura va lokatsiya domeni

Universitet ichidagi bino, auditoriya va kafedra/bo'limlarni saqlaydi.

```mermaid
erDiagram
    UNIVERSITY ||--o{ BUILDING : "university_id"
    BUILDING ||--o{ AUDITORIUM : "building_id"
    REFERENCE ||--o{ AUDITORIUM : "auditoriumType_id"
    REFERENCE ||--o{ DEPARTMENT : "localityType_id / structureType_id"
```

| Model | DB table | Vazifasi | Asosiy bog'lanishlar |
| --- | --- | --- | --- |
| `University` | `university` | Universitetning nomi, API kaliti, API URL, logotip va manzilini saqlaydi. | `Building.university -> University` |
| `Building` | `building` | Universitet binosi haqidagi ma'lumotlar: nom, aktivlik, qavatlar soni, kamera/person statistikasi. | `university -> University`, `Auditorium.building -> Building` |
| `Department` | `department` | Kafedra/fakultet/bo'lim strukturasini yuritadi. `parent` orqali ierarxiya mantiqan saqlanadi. | `locality_type -> Reference`, `structure_type -> Reference`, `Employee.department/faculty`, `Student.department`, `Schedule.department/faculty`, `StudentGroup.department`, `UserRoleScope.department` |
| `Auditorium` | `auditorium` | Dars xonasi yoki auditoriya ma'lumotlari: kod, nom, tur, sig'im, qavat, status va kamera/person statistikasi. | `building -> Building`, `auditorium_type -> Reference`, `Schedule.auditorium`, `SmartCamera.auditorium`, `AuditoriumCamera.auditorium` |

### 3.3. Kamera va video-konfiguratsiya domeni

Kameralar, ularning auditoriyaga biriktirilishi, stream sozlamalari va ROI chegaralarini saqlaydi.

```mermaid
erDiagram
    AUDITORIUM ||--o{ SMART_CAMERA : "auditorium_id"
    AUDITORIUM ||--o{ AUDITORIUM_CAMERA : "auditorium_id"
    CAMERA ||--o{ AUDITORIUM_CAMERA : "camera_id"
    CAMERA ||--|| CAMERA_ROI : "camera_id"
    USERS ||--o{ CAMERA_ROI : "updated_by_id"
```

| Model | DB table | Vazifasi | Asosiy bog'lanishlar |
| --- | --- | --- | --- |
| `Camera` | `cameras` | Klassik kamera/RTSP qurilmasi sozlamalari: IP, login/password, stream format, kanal, port, path va SKUD device ID. | `AuditoriumCamera.camera -> Camera`, `CameraRoi.camera -> Camera` |
| `AuditoriumCamera` | `auditorium_camera` | `Auditorium` va `Camera` o'rtasidagi many-to-many bog'lovchi jadval. Bitta auditoriyada bir nechta kamera, bitta kamera esa mapping orqali auditoriyaga biriktiriladi. | `auditorium -> Auditorium`, `camera -> Camera`, composite PK = (`auditorium`, `camera`) |
| `CameraRoi` | `camera_rois` | Har bir kamera uchun bitta ROI hududini saqlaydi: x/y, width/height, frame size va oxirgi o'zgartirgan user. Bu AI qaysi zonadan yuz qidirishini cheklaydi. | `camera -> Camera` OneToOne, `updated_by -> LegacyUser` |
| `SmartCamera` | `smart_cameras` | Edge/AI kamera yoki smart device metadata va RTSP sozlamalarini saqlaydi: device_id, mac, lib/software versiyalar, network koordinatalar, heartbeat. | `auditorium -> Auditorium` |

Muhim eslatma: `CameraRoi`da `camera` OneToOne, demak har bir kamera uchun ko'pi bilan bitta ROI yozuvi bo'ladi. Check constraintlar ROI koordinatalari manfiy bo'lmasligini va width/height musbat bo'lishini tekshiradi.

### 3.4. Xodim, guruh, talaba va fan domeni

Bu qatlam o'quv jarayonining asosiy akademik obyektlarini saqlaydi.

```mermaid
erDiagram
    DEPARTMENT ||--o{ EMPLOYEE : "department_id / faculty_id"
    DEPARTMENT ||--o{ STUDENT_GROUP : "department_id"
    EMPLOYEE ||--o{ STUDENT_GROUP : "tutor_id"
    STUDENT_GROUP ||--o{ STUDENT : "group_id"
    DEPARTMENT ||--o{ STUDENT : "department_id"
    REFERENCE ||--o{ STUDENT : "semester/specialty/... lookup FKs"
    REFERENCE ||--o{ EMPLOYEE : "academic/status/... lookup FKs"
    REFERENCE ||--o{ SUBJECT : "educationType_id / subjectGroup_id"
```

| Model | DB table | Vazifasi | Asosiy bog'lanishlar |
| --- | --- | --- | --- |
| `Employee` | `employee` | Xodim/o'qituvchi profili: FIO, department/faculty, akademik daraja/unvon, ish status/type/form, tug'ilgan sana, rasm, hash, HEMIS status. | `department -> Department`, `faculty -> Department`, `academic_degree/rank/status/type/form/staff_position/gender -> Reference`, `StudentGroup.tutor`, `Schedule.employee`, `FaceData.employee`, `AiAttendanceEmployee.employee`, `LegacyUser.employee` |
| `StudentGroup` | `group` | Talabalar guruhi: nomi, department, specialty, tutor va HEMIS status. | `department -> Department`, `specialty -> Reference`, `tutor -> Employee`, `Student.group`, `Schedule.group` |
| `Student` | `student` | Talaba profili: akademik holat, guruh, kafedra, semester, specialty, turli reference klassifikatorlar, FIO, rasm, hash, GPA/grade, tug'ilgan sana, graduate flag va HEMIS status. | `department -> Department`, `group -> StudentGroup`, `semester/specialty/university/accommodation/citizenship/current_* / education_* / gender / level / payment_form / province / social_category / student_status / student_type / terrain / country / district -> Reference`, `Schedule` orqali darslar, `FaceData.student`, `AiAttendance.student`, `AiAttendanceFinal.student`, `Attendance.student`, `LegacyUser.student` |
| `Subject` | `subject` | Fan ma'lumotlari: HEMIS ID, code, name, active flag, education type va subject group. | `education_type -> Reference`, `subject_group -> Reference`, `Schedule.subject` |

Muhim eslatma: `Student.university` modeli `University`ga emas, `Reference`ga ulanadi. Bu legacy schema'da talabaning universitet qiymati HEMIS reference sifatida kelayotganini bildiradi, real `university` table esa alohida integratsiya/config ma'lumotlarini saqlaydi.

### 3.5. Dars jadvali va akademik session domeni

```mermaid
erDiagram
    AUDITORIUM ||--o{ SCHEDULE : "auditorium_id"
    DEPARTMENT ||--o{ SCHEDULE : "department_id / faculty_id"
    EMPLOYEE ||--o{ SCHEDULE : "employee_id"
    STUDENT_GROUP ||--o{ SCHEDULE : "group_id"
    SUBJECT ||--o{ SCHEDULE : "subject_id"
    REFERENCE ||--o{ SCHEDULE : "semester_id / trainingType_id"
```

| Model | DB table | Vazifasi | Asosiy bog'lanishlar |
| --- | --- | --- | --- |
| `Schedule` | `schedule` | Dars jadvali yozuvi. Qaysi sana, qaysi para/vaqt oralig'i, qaysi auditoriya, qaysi department/faculty, qaysi o'qituvchi, qaysi guruh, qaysi fan va training type ekanini saqlaydi. | `auditorium -> Auditorium`, `department/faculty -> Department`, `employee -> Employee`, `group -> StudentGroup`, `semester/training_type -> Reference`, `subject -> Subject`, `AiAttendance.schedule`, `AiAttendanceEmployee.schedule`, `AiAttendanceFinal.schedule`, `Attendance.schedule` |

`Schedule.lesson_pair` JSON formatda saqlanadi. Dumpdagi misol:

```json
{"start_time": "08:00", "end_time": "08:45", "lesson_number": 1}
```

Bu degani bitta jadval yozuvi nafaqat sanani, balki aynan nechinchi para va uning start/end vaqtini ham ichida olib yuradi.

### 3.6. Face embedding va AI davomat domeni

Bu tizimning eng asosiy ishchi qatlami.

```mermaid
erDiagram
    STUDENT ||--o{ FACE_DATA : "student_id"
    EMPLOYEE ||--o{ FACE_DATA : "employee_id"

    STUDENT ||--o{ AI_ATTENDANCE : "student_id"
    SCHEDULE ||--o{ AI_ATTENDANCE : "schedule_id"

    EMPLOYEE ||--o{ AI_ATTENDANCE_EMPLOYEE : "employee_id"
    SCHEDULE ||--o{ AI_ATTENDANCE_EMPLOYEE : "schedule_id"

    AI_ATTENDANCE ||--o| AI_ATTENDANCE_FINAL : "ai_attendance_id"
    STUDENT ||--o{ AI_ATTENDANCE_FINAL : "student_id"
    SCHEDULE ||--o{ AI_ATTENDANCE_FINAL : "schedule_id"

    STUDENT ||--o{ ATTENDANCE : "student_id"
    SCHEDULE ||--o{ ATTENDANCE : "schedule_id"
```

| Model | DB table | Vazifasi | Asosiy bog'lanishlar |
| --- | --- | --- | --- |
| `FaceData` | `face_data` | Talaba yoki xodim yuzining rasm manzili va embedding vektorini saqlaydi. Face recognition qidiruvining asosiy biometrik bazasi shu jadval. | `student -> Student`, `employee -> Employee` |
| `AiAttendance` | `ai_attendance` | AI talaba yuzini kameradan topganda hosil bo'ladigan boshlang'ich davomat eventi. Arrived time, lesson time, lesson date, late flag va rasm saqlanadi. | `student -> Student`, `schedule -> Schedule`, `AiAttendanceFinal.ai_attendance` |
| `AiAttendanceEmployee` | `ai_attendance_employee` | AI xodim/o'qituvchi uchun topgan davomat eventi. Talaba emas, `Employee` bilan bog'lanadi. | `employee -> Employee`, `schedule -> Schedule` |
| `AiAttendanceFinal` | `ai_attendance_final` | AI topgan eventning yakuniy/tasdiqlangan versiyasi. Similarity score, status, source, review flag, kim tasdiqlagani va qachon tasdiqlagani shu yerda saqlanadi. | `ai_attendance -> AiAttendance` OneToOne, `schedule -> Schedule`, `student -> Student` |
| `Attendance` | `attendance` | Talabaning darsga kelmagan/kelgan holatini akademik attendance sifatida saqlaydigan jadval. `absent_on`, `absent_off`, `lesson_date` kabi maydonlar bilan yakuniy yoki HEMISga yaqin attendance holatini yuritadi. | `student -> Student`, `schedule -> Schedule` |

Muhim eslatmalar:

| Nuqta | Izoh |
| --- | --- |
| `FaceData.embedding` | Hozir `JSONField` qilib saqlangan, chunki serverda `vector` extension yo'q edi. Demak embeddinglar import qilingan, lekin pgvector similarity query uchun keyin extension yoqish kerak bo'ladi. |
| `AiAttendanceFinal.ai_attendance` | OneToOne, ya'ni bitta AI eventdan ko'pi bilan bitta final record chiqadi. |
| `AiAttendanceFinal.camera_id` | Hozir oddiy `BigIntegerField`, `Camera` FK emas. Legacy dumpda ham constraint yo'q edi. |
| `AiAttendanceFinal.confirmed_by` | Hozir oddiy `BigIntegerField`, `LegacyUser` FK emas. Agar auditni ORM orqali kuchaytirish kerak bo'lsa, keyin FKga aylantirish mumkin. |

### 3.7. Foydalanuvchi, rol, permission va scope domeni

Bu qatlam tizimga kirish, huquqlar va qaysi bo'lim/speciality doirasida rol ishlashini boshqaradi.

```mermaid
erDiagram
    EMPLOYEE ||--o| USERS : "employee_id"
    STUDENT ||--o| USERS : "student_id"

    USERS ||--o{ USER_ROLES : "user_id"
    ROLES ||--o{ USER_ROLES : "role_id"

    USERS ||--o{ USER_PERMISSIONS : "user_id"
    PERMISSIONS ||--o{ USER_PERMISSIONS : "permission_id"

    ROLES ||--o{ ROLE_PERMISSIONS : "role_id"
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : "permission_id"

    USERS ||--o{ USER_ROLE_SCOPES : "user_id"
    ROLES ||--o{ USER_ROLE_SCOPES : "role_id"
    DEPARTMENT ||--o{ USER_ROLE_SCOPES : "department_id"
    REFERENCE ||--o{ USER_ROLE_SCOPES : "speciality_id"
```

| Model | DB table | Vazifasi | Asosiy bog'lanishlar |
| --- | --- | --- | --- |
| `LegacyUser` | `users` | Legacy tizim foydalanuvchi akkaunti: username, email, password hash, status flaglar, login audit, profil turi va optional student/employee profili bilan 1-1 bog'lanish. | `employee -> Employee` OneToOne, `student -> Student` OneToOne, `UserRole.user`, `UserPermission.user`, `UserRoleScope.user`, `Support.user`, `CameraRoi.updated_by` |
| `Role` | `roles` | Tizimdagi rol nomi va rangini saqlaydi. Masalan admin, operator, manager kabi rollar shu jadvaldan keladi. | `UserRole.role`, `RolePermission.role`, `UserRoleScope.role` |
| `Permission` | `permissions` | Mayda granular huquqlar ro'yxati. `name`, `source`, `description` bilan saqlanadi. | `RolePermission.permission`, `UserPermission.permission` |
| `RolePermission` | `role_permissions` | Qaysi rolga qaysi permissionlar tegishli ekanini ko'rsatadigan M2M jadval. | `role -> Role`, `permission -> Permission`, composite PK = (`role`, `permission`) |
| `UserRole` | `user_roles` | Foydalanuvchiga berilgan rollarni saqlaydi. | `user -> LegacyUser`, `role -> Role`, composite PK = (`user`, `role`) |
| `UserPermission` | `user_permissions` | Foydalanuvchiga role'dan tashqari to'g'ridan-to'g'ri berilgan permissionlar. | `user -> LegacyUser`, `permission -> Permission`, composite PK = (`user`, `permission`) |
| `UserRoleScope` | `user_role_scopes` | Rolning qaysi department yoki speciality doirasida ishlashini cheklaydi. Masalan, user admin bo'lishi mumkin, lekin faqat bitta kafedra yoki yo'nalish bo'yicha. | `user -> LegacyUser`, `role -> Role`, `department -> Department`, `speciality -> Reference` |

`LegacyUser.profile_type` enum orqali user qaysi profil turiga mansubligini bildiradi:

| Qiymat | Ma'nosi |
| --- | --- |
| `STUDENT` | Talaba akkaunti |
| `TEACHER` | O'qituvchi akkaunti |
| `EMPLOYEE` | Xodim akkaunti |
| `ADMIN` | Administrator akkaunti |

Muhim eslatma: `LegacyUser` Django'ning standart `auth.User` modeli emas, balki legacy `users` table'iga moslashtirilgan alohida model. Django admin/auth app migratsiyalari ham mavjud, lekin import qilingan foydalanuvchi ma'lumotlari aynan `legacy_data_legacyuser` emas, `users` jadvaliga bog'langan `LegacyUser` modelda turadi.

### 3.8. Support domeni

```mermaid
erDiagram
    USERS ||--o{ SUPPORTS : "user_id"
```

| Model | DB table | Vazifasi | Asosiy bog'lanishlar |
| --- | --- | --- | --- |
| `Support` | `supports` | Foydalanuvchi yuborgan support/ticket murojaatlari: title, description, status, image va kim ochgani. | `user -> LegacyUser` |

## 4. Enum va abstract model mantiqi

| Model/Enum | Vazifasi |
| --- | --- |
| `HemisStatus` | `active` / `removed` holatlarini bir xil standartda saqlaydi. `Employee`, `StudentGroup`, `Student`, `Schedule`, `Auditorium` kabi modellarda ishlatiladi. |
| `ProfileType` | User profil turini belgilaydi: `STUDENT`, `TEACHER`, `EMPLOYEE`, `ADMIN`. |
| `RtspUrlFormat` | Kamera stream URL formatini tanlash uchun enum. `Camera` va `SmartCamera`da ishlatiladi. |
| `NullableTimestampsModel` | `created_at` va `updated_at` maydonlarini ko'p modellarga umumiy qilib beradi. |

## 5. Muhim relationship qoidalari

| Relationship turi | Qayerda ishlatilgan | Mazmuni |
| --- | --- | --- |
| `ForeignKey(PROTECT)` | Ko'p akademik va reference bog'lanishlarda | Parent yozuv bor ekan childni saqlaydi, parentni bexosdan o'chirishni cheklaydi |
| `ForeignKey(RESTRICT)` | `AuditoriumCamera`, `UserRoleScope.role` | Bog'langan child bor bo'lsa parent o'chirishni cheklaydi |
| `ForeignKey(CASCADE)` | `CameraRoi.camera`, `UserRoleScope.user/department/speciality` | Parent o'chsa child ham o'chadi |
| `ForeignKey(SET_NULL)` | `CameraRoi.updated_by` | User o'chsa ROI audit maydoni `NULL` bo'ladi |
| `OneToOneField` | `LegacyUser.employee`, `LegacyUser.student`, `CameraRoi.camera`, `AiAttendanceFinal.ai_attendance` | Har ikki tomonning maksimal bittadan yozuvga bog'lanishini ta'minlaydi |
| `CompositePrimaryKey` | `AuditoriumCamera`, `RolePermission`, `UserPermission`, `UserRole` | Join jadvalda takroriy juftliklarni oldini oladi va juftlikni birlamchi kalit qiladi |

## 6. Tizimning asosiy data-flow ssenariylari

### 6.1. Reference va akademik master data oqimi

1. Tashqi HEMIS yoki legacy manbadan `Classifier` va `Reference` lookup ma'lumotlari keladi.
2. `University`, `Building`, `Department`, `Auditorium` tashkiliy tuzilma shakllanadi.
3. `Employee`, `StudentGroup`, `Student`, `Subject`, `Schedule` akademik model qatlami to'ldiriladi.

Natija: AI attendance uchun kerak bo'ladigan "kim", "qayerda", "qaysi darsda", "qaysi guruh/fan" konteksti tayyor bo'ladi.

### 6.2. Face enrollment oqimi

1. Talaba yoki xodim profili `Student` / `Employee` jadvalida mavjud bo'ladi.
2. Shu shaxs uchun rasm va embedding `FaceData`ga yoziladi.
3. Keyin kamera oqimidan kelgan yuz embeddinglari shu bazadagi `FaceData.embedding` bilan solishtiriladi.

Natija: tizim kamerada ko'ringan yuz kimga tegishli ekanini aniqlash uchun biometrik bazaga ega bo'ladi.

### 6.3. Kamera va ROI sozlash oqimi

1. Kamera qurilmalari `Camera` yoki `SmartCamera`da ro'yxatdan o'tadi.
2. Kamera qaysi auditoriyaga tegishli ekani `AuditoriumCamera` yoki `SmartCamera.auditorium` orqali belgilanadi.
3. Agar faqat xonaning ma'lum hududidan yuz qidirish kerak bo'lsa, `CameraRoi`da ROI koordinatalari saqlanadi.

Natija: AI model qaysi streamdan va qaysi zona ichidan yuz izlashini aniq biladi.

### 6.4. AI attendance oqimi

1. Dars jadvali `Schedule`da bor.
2. Kamera streamdan yuz topiladi.
3. Face matching orqali talaba aniqlansa, `AiAttendance` yozuvi yaratiladi.
4. Agar xodim/o'qituvchi aniqlansa, `AiAttendanceEmployee` yozuvi yaratiladi.
5. Tekshiruv/tasdiqlash bosqichidan keyin `AiAttendanceFinal`da final record shakllanadi.
6. Akademik davomat hisobi yoki integratsiya uchun `Attendance` jadvali ishlatiladi.

Natija: raw AI eventdan boshlab yakuniy tasdiqlangan attendance yozuvigacha bo'lgan zanjir DBda saqlanadi.

### 6.5. RBAC oqimi

1. User akkaunti `LegacyUser`da turadi.
2. Userga rollar `UserRole` orqali biriktiriladi.
3. Har rolga permissionlar `RolePermission` orqali ulanadi.
4. Userga qo'shimcha individual permission kerak bo'lsa, `UserPermission` ishlaydi.
5. Rol faqat ma'lum department yoki speciality doirasida ishlashi kerak bo'lsa, `UserRoleScope` orqali cheklanadi.

Natija: tizim foydalanuvchining nafaqat "nima qila olishi", balki "qaysi tashkiliy doirada qila olishi"ni ham DB darajasida saqlaydi.

## 7. Model-by-model qisqa katalog

| Model | Qisqa vazifa |
| --- | --- |
| `Classifier` | Reference qiymatlari uchun klassifikator turini saqlaydi |
| `Reference` | Lookup/dictionary qiymatlarini saqlaydi |
| `University` | Universitet konfiguratsiyasi va integratsiya metadata |
| `Building` | Bino ma'lumotlari |
| `Department` | Kafedra/fakultet/bo'lim struktura ma'lumotlari |
| `Employee` | Xodim/o'qituvchi profili |
| `Camera` | Oddiy RTSP kamera sozlamalari |
| `LegacyUser` | Legacy user akkauntlari |
| `Auditorium` | Dars xonalari |
| `AuditoriumCamera` | Auditoriya-kamera M2M bog'lovchi jadval |
| `CameraRoi` | Kamera ROI hududi |
| `StudentGroup` | Talaba guruhi |
| `Student` | Talaba profili |
| `Subject` | Fan ma'lumotlari |
| `Schedule` | Dars jadvali |
| `AiAttendance` | AI aniqlagan talaba attendance eventi |
| `AiAttendanceEmployee` | AI aniqlagan xodim/o'qituvchi attendance eventi |
| `AiAttendanceFinal` | Final/tasdiqlangan AI attendance |
| `Attendance` | Akademik davomat yozuvi |
| `FaceData` | Yuz rasmi va embedding bazasi |
| `SmartCamera` | Smart/edge kamera metadata va stream konfiguratsiyasi |
| `Permission` | Granular huquqlar |
| `Role` | Rollar |
| `RolePermission` | Rol-permission M2M |
| `Support` | Support ticket/murojaat |
| `UserPermission` | User-permission M2M |
| `UserRole` | User-role M2M |
| `UserRoleScope` | Rolning department/speciality scope cheklovi |

## 8. Import arxitekturasi ham shu schema bilan qanday ishlaydi?

`backup.sql` importi quyidagi qatlamda qurilgan:

| Fayl | Vazifasi |
| --- | --- |
| `legacy_data/services/sql_dump_importer.py` | `COPY ... FROM stdin` bloklarini o'qiydi, qiymatlarni Python/Django turlariga konvert qiladi, FK dependency tartibida `bulk_create` qiladi, kerak bo'lsa truncate qiladi va sequence'larni reset qiladi |
| `legacy_data/management/commands/import_backup_sql.py` | Management command wrapper. `sql_file`, `--batch-size`, `--truncate` argumentlarini qabul qiladi va importer servisni chaqiradi |
| `legacy_data/models.py` | Legacy DB schema'ni Django ORM model sifatida beradi |

Import dependency tartibi FK grafidan avtomatik topiladi. Ya'ni avval parent/master jadval, keyin child/join jadval insert qilinadi. Shu sabab `Student`dan oldin `Department`, `Reference`, `StudentGroup`, `Employee` kabi bog'liq model qatlamlari kiritiladi.

## 9. Amaliy xulosa

Bu schema'ni biznes mantiq bo'yicha 3 markaziy yadroga ajratish mumkin:

| Yadro | Nimalar kiradi | Nima uchun muhim |
| --- | --- | --- |
| Akademik master data | `Department`, `StudentGroup`, `Student`, `Employee`, `Subject`, `Schedule`, `Reference`, `Classifier` | Davomatning kontekstini beradi |
| Kamera + AI biometrik qatlam | `Camera`, `SmartCamera`, `Auditorium`, `AuditoriumCamera`, `CameraRoi`, `FaceData`, `AiAttendance`, `AiAttendanceEmployee`, `AiAttendanceFinal`, `Attendance` | Face recognition va attendance pipeline'ni yuritadi |
| Access control va service qatlam | `LegacyUser`, `Role`, `Permission`, `UserRole`, `UserPermission`, `RolePermission`, `UserRoleScope`, `Support` | Kim tizimga kirishi, nima qila olishi va qaysi scope'da ishlashini boshqaradi |

Shu uchta yadro birlashganda tizimning umumiy ishlash mantiqi quyidagicha bo'ladi:

```mermaid
flowchart LR
    MASTER[Akademik master data] --> CONTEXT[Schedule + Student/Employee context]
    CAMERA[Kamera + ROI + Auditorium mapping] --> DETECT[Face detection / recognition]
    FACE[FaceData embedding bazasi] --> DETECT
    CONTEXT --> DETECT
    DETECT --> RAW[AiAttendance / AiAttendanceEmployee]
    RAW --> REVIEW[AiAttendanceFinal]
    REVIEW --> ACADEMIC[Attendance]
    USERS[LegacyUser + RBAC] --> REVIEW
    USERS --> ADMIN[Admin/Operator amallari]
```

Agar xohlasangiz, keyingi bosqichda men shu `db.md` asosida alohida `ERD.md` ham chiqarib, har bir jadval uchun `PK`, `FK`, `unique`, `nullable`, `enum`, `index/constraint` larni yanada texnik formatda jadval-jadval qilib yozib beraman.
