# Attendance Runbook

Bu hujjat lokal `task_face` loyihasini ochish, AI preview ko'rish, `ArcFace` bilan davomat yozish va xatolarni tekshirish uchun bitta joydagi amaliy yo'riqnoma.

Hujjat yozilgan paytdagi holat:

- Django server to'xtatilgan
- attendance workerlar to'xtatilgan
- lokal ish rejimi `ArcFace` backend bilan yozilgan
- AI overlay endi worker chizgan tayyor frame orqali browserga beriladi

## 1. Maqsad

Tizimning vazifasi:

1. kameradan live stream olish
2. `ArcFace` bilan yuzni tanish
3. tanilgan odamni jadval va mappingga qarab davomatga yozish
4. browserda `Unknown` yoki ism-familiya ko'rsatilgan AI preview berish

## 2. Asosiy oqim

Ishlash ketma-ketligi:

1. `run_attendance_worker` kamera streamini o'qiydi
2. `LiveFaceRecognitionPipeline` `arcface_embedding` bilan tanish qiladi
3. `LiveAttendanceWriter` quyidagi jadvallarga yozadi:
   `AiAttendance`, `AiAttendanceFinal`, `Attendance`
4. worker annotatsiya qilingan frame'ni `.runtime_worker_previews/camera_<id>.jpg` ga yozadi
5. browserdagi `camera/worker-feed/` shu JPEG'dan MJPEG oqim beradi
6. monitor sahifada shu AI oqim ko'rinadi

Muhim farq:

- `Remote Preview` faqat original kamera preview, unda AI yozuvlari chiqmaydi
- `AI Recognition Feed` ichida `Unknown`, ism-familiya va similarity chiqadi
- davomat aynan worker recognition oqimidan yoziladi

## 3. Muhim fayllar

- `legacy_data/management/commands/run_attendance_worker.py`
  Bitta kamera uchun attendance worker.
- `legacy_data/services/live_face_recognition.py`
  Detection, embedding search, track va bbox label chizish.
- `legacy_data/services/live_attendance_writer.py`
  Schedule topish va DB'ga davomat yozish.
- `legacy_data/services/worker_preview_feed.py`
  Worker chizgan frame'ni browserga uzatish.
- `legacy_data/templates/legacy_data/face_camera_monitor.html`
  11 ta kamera monitor sahifasi.
- `legacy_data/templates/legacy_data/face_camera.html`
  Bitta kamera detail sahifasi.
- `scripts/start_local_attendance_runtime.sh`
  Tez start helper script.
- `scripts/stop_local_attendance_runtime.sh`
  Tez stop helper script.

## 4. Lokal kamera ro'yxati

Hozir lokal DB ichida ishlatiladigan 11 ta kamera:

| camera_id | camera_name | auditorium |
| --- | --- | --- |
| 1 | 44-Xona | 44-xona |
| 2 | 72-Xona | 72-xona |
| 3 | 54-Xona | 54-xona |
| 4 | 42-Xona | 42-xona |
| 5 | 48-Xona | 48-xona |
| 6 | 46-Xona | 46-xona |
| 7 | 29-Xona | 29-xona |
| 8 | 55-Xona | 55-xona |
| 9 | 45-Xona | 45-xona |
| 10 | 64-Xona | 64-xona |
| 11 | 53-Xona | 53-xona |

Hozircha chetga chiqarilgan kameralar:

- `43`
- `56`
- `59`
- `61`
- `69`

Sabab:

- stream ishlashi mumkin
- lekin lokal DB ichida `Camera` va/yoki `Auditorium` mapping to'liq tayyor emas

## 5. Ishga tushirishdan oldingi talablar

Quyidagilar tayyor bo'lishi kerak:

- `.venv` mavjud bo'lishi kerak
- `ml_models/face_detection_yunet_2023mar.onnx` mavjud bo'lishi kerak
- `ml_models/w600k_r50.onnx` mavjud bo'lishi kerak
- lokal PostgreSQL `127.0.0.1:55433` da ishlashi kerak
- lokal DB ichida `arcface_embedding` to'ldirilgan bo'lishi kerak

## 6. Postgres'ni ochish

Lokal Postgres'ni ochish:

```bash
cd /Users/macbookm4pro/Desktop/task_face
pg_ctl -D .runtime_pgdata -l .runtime_pg.log -o "-p 55433 -k /tmp -c listen_addresses=127.0.0.1" start
```

Postgres'ni to'xtatish:

```bash
cd /Users/macbookm4pro/Desktop/task_face
pg_ctl -D .runtime_pgdata stop
```

## 7. ArcFace embedding tekshirish yoki qayta generatsiya

Embedding generatsiya:

```bash
cd /Users/macbookm4pro/Desktop/task_face
DB_HOST=127.0.0.1 DB_PORT=55433 DB_USER=face_user DB_PASSWORD=change-me DB_NAME=face_db DEBUG=True ./.venv/bin/python manage.py generate_arcface_embeddings
```

Qisqa tekshiruv:

```bash
cd /Users/macbookm4pro/Desktop/task_face
DB_HOST=127.0.0.1 DB_PORT=55433 DB_USER=face_user DB_PASSWORD=change-me DB_NAME=face_db DEBUG=True ./.venv/bin/python manage.py shell -c "from legacy_data.models import FaceData; print(FaceData.objects.exclude(arcface_embedding__isnull=True).count())"
```

Production yo'l:

- backend: `arcface`
- embedding field: `arcface_embedding`

Vaqtinchalik legacy yo'l:

- backend: `sface`
- embedding field: `new_embedding`

`SFace` faqat emergency yoki solishtirish uchun ishlatiladi. Asosiy runtime `ArcFace`.

## 8. Django serverni ochish

Tavsiya etilgan usul:

```bash
cd /Users/macbookm4pro/Desktop/task_face
DB_HOST=127.0.0.1 DB_PORT=55433 DB_USER=face_user DB_PASSWORD=change-me DB_NAME=face_db DEBUG=True ALLOWED_HOSTS=127.0.0.1,localhost,testserver ./.venv/bin/python manage.py runserver 127.0.0.1:8000 --noreload
```

Agar dev server AI so'rovlarida notekis bo'lsa:

```bash
cd /Users/macbookm4pro/Desktop/task_face
DB_HOST=127.0.0.1 DB_PORT=55433 DB_USER=face_user DB_PASSWORD=change-me DB_NAME=face_db DEBUG=True ALLOWED_HOSTS=127.0.0.1,localhost,testserver ./.venv/bin/python manage.py runserver 127.0.0.1:8000 --noreload --nothreading
```

## 9. Workerlarni ishga tushirish

### Variant A. Eng ishonchli usul

Har bir worker'ni alohida terminal tab ichida ishga tushirish.

Misol `cam8` uchun:

```bash
cd /Users/macbookm4pro/Desktop/task_face
DB_HOST=127.0.0.1 DB_PORT=55433 DB_USER=face_user DB_PASSWORD=change-me DB_NAME=face_db DEBUG=True ./.venv/bin/python manage.py run_attendance_worker --source https://edu-api.devel.uz/cam8/video1_stream.m3u8 --backend arcface --camera-id 8
```

Qolgan kameralar uchun `cam8` va `camera-id 8` qismini mos ravishda `1..11` ga almashtiriladi.

### Variant B. Tez start helper script

```bash
cd /Users/macbookm4pro/Desktop/task_face
./scripts/start_local_attendance_runtime.sh
```

Eslatma:

- bu script `nohup` bilan fon rejimida ochadi
- ayrim sandbox yoki tashqi sessiyalarda child process saqlanmasligi mumkin
- oddiy foydalanuvchi terminalida ko'pincha ishlaydi
- eng ishonchli variant baribir alohida terminal tab

## 10. To'xtatish

### Variant A. Alohida terminal ishlatilgan bo'lsa

Har terminalda `Ctrl+C`.

### Variant B. Helper script ishlatilgan bo'lsa

```bash
cd /Users/macbookm4pro/Desktop/task_face
./scripts/stop_local_attendance_runtime.sh
```

### Tekshiruv

Server to'xtaganini tekshirish:

```bash
lsof -iTCP:8000 -sTCP:LISTEN -n -P
```

Natija bo'sh bo'lsa, sayt o'chgan.

## 11. Browser URL'lar

Asosiy monitor:

```text
http://127.0.0.1:8000/camera/monitor/?backend=arcface
```

Tanlangan kamera bilan monitor:

```text
http://127.0.0.1:8000/camera/monitor/?backend=arcface&camera_id=8
```

Bitta kamera detail:

```text
http://127.0.0.1:8000/camera/?source=https://edu-api.devel.uz/cam8/video1_stream.m3u8&backend=arcface&camera_id=8
```

Attendance dashboard:

```text
http://127.0.0.1:8000/attendance/
```

Worker AI feed:

```text
http://127.0.0.1:8000/camera/worker-feed/?camera_id=8
```

## 12. Browserda nimaga qarash kerak

Monitor sahifada:

- `AI Recognition Feed`
  Bu yerda qizil bbox bilan `Unknown`, yashil bbox bilan ism-familiya va foiz chiqadi.
- `Remote Preview`
  Bu original kamera player, unda AI yozuvi bo'lmaydi.
- `So'nggi Davomatlar`
  Tanilgan odam DB'ga yozilganda shu yerda ko'rinadi.

Detail sahifada:

- `Server AI Feed`
  Endi worker preview'dan o'qiladi
- shu blok attendance yozayotgan haqiqiy recognition oqimi bilan bir xil bo'lishi kerak

## 13. Davomat qaysi shartlarda yoziladi

Davomat yozilishi uchun:

1. kamera worker frame o'qishi kerak
2. yuz topilishi kerak
3. embedding `arcface_embedding` bilan mos kelishi kerak
4. similarity threshold'dan o'tishi kerak
5. student schedule topilishi kerak
6. kamera `AuditoriumCamera` orqali mapped bo'lishi kerak

Yoziladigan jadvallar:

- `AiAttendance`
- `AiAttendanceFinal`
- `Attendance`

## 14. AI overlay ko'rinmasa tekshiruv

Ketma-ket tekshiruv:

1. server ishlayaptimi

```bash
lsof -iTCP:8000 -sTCP:LISTEN -n -P
```

2. worker ishlayaptimi

```bash
ps -o pid,etime,stat,command -ax | rg "manage.py run_attendance_worker"
```

3. worker preview fayli chiqayaptimi

```bash
cd /Users/macbookm4pro/Desktop/task_face
ls -lah .runtime_worker_previews
```

`camera_8.jpg` kabi fayl bo'lsa, worker chizilgan frame yozmoqda.

4. worker feed browserga oqim berayaptimi

```bash
curl -sv --max-time 3 "http://127.0.0.1:8000/camera/worker-feed/?camera_id=8" -o /tmp/cam8.bin
```

`HTTP/1.1 200 OK` va fayl hajmi oshsa, AI preview chiqyapti.

5. browserni `hard refresh` qiling

Sabab:

- monitor sahifa eski HTML yoki eski `img src` ni cache qilgan bo'lishi mumkin

## 15. Davomat yozilmasa tekshiruv

1. so'nggi AI yozuvlari:

```bash
cd /Users/macbookm4pro/Desktop/task_face
DB_HOST=127.0.0.1 DB_PORT=55433 DB_USER=face_user DB_PASSWORD=change-me DB_NAME=face_db DEBUG=True ./.venv/bin/python manage.py shell -c "from legacy_data.models import AiAttendanceFinal; print(list(AiAttendanceFinal.objects.order_by('-id').values_list('id','student_id','camera_id','schedule_id','status','source','timestamp')[:10]))"
```

2. so'nggi official attendance:

```bash
cd /Users/macbookm4pro/Desktop/task_face
DB_HOST=127.0.0.1 DB_PORT=55433 DB_USER=face_user DB_PASSWORD=change-me DB_NAME=face_db DEBUG=True ./.venv/bin/python manage.py shell -c "from legacy_data.models import Attendance; print(list(Attendance.objects.order_by('-id').values_list('id','student_id','schedule_id','lesson_date')[:10]))"
```

3. kamera mapping:

- `camera_id` lokal `Camera` ichida bo'lishi kerak
- `AuditoriumCamera` mapping bo'lishi kerak
- schedule shu auditorium va group bilan topilishi kerak

## 16. Ma'lum cheklovlar

- `cam8` HLS oqimi notekis bo'lishi mumkin, worker auto reconnect qiladi
- ayrim streamlarda ffmpeg/OpenCV warning chiqadi, lekin worker qayta urinadi
- lokal runtime lokal DB'ga yozadi, remote production DB'ga emas
- `43, 56, 59, 61, 69` kameralar hozir lokal mappingdan tashqarida

## 17. Tavsiya etilgan ish tartibi

Har safar quyidagi tartib:

1. Postgres'ni ochish
2. embedding tayyorligini tekshirish
3. Django serverni ochish
4. workerlarni ochish
5. `camera/monitor/?backend=arcface` ni ochish
6. `AI Recognition Feed` blokda `Unknown` yoki ism ko'rinishini tekshirish
7. `So'nggi Davomatlar` paneli va `Attendance` sahifadan yozuvlarni tekshirish
8. ish tugagach avval workerlar, keyin Django, keyin Postgres'ni to'xtatish

## 18. Eng qisqa cheat sheet

Postgres:

```bash
pg_ctl -D .runtime_pgdata -l .runtime_pg.log -o "-p 55433 -k /tmp -c listen_addresses=127.0.0.1" start
```

Django:

```bash
DB_HOST=127.0.0.1 DB_PORT=55433 DB_USER=face_user DB_PASSWORD=change-me DB_NAME=face_db DEBUG=True ALLOWED_HOSTS=127.0.0.1,localhost,testserver ./.venv/bin/python manage.py runserver 127.0.0.1:8000 --noreload
```

Worker misol:

```bash
DB_HOST=127.0.0.1 DB_PORT=55433 DB_USER=face_user DB_PASSWORD=change-me DB_NAME=face_db DEBUG=True ./.venv/bin/python manage.py run_attendance_worker --source https://edu-api.devel.uz/cam8/video1_stream.m3u8 --backend arcface --camera-id 8
```

Monitor:

```text
http://127.0.0.1:8000/camera/monitor/?backend=arcface&camera_id=8
```

To'xtatish:

```bash
./scripts/stop_local_attendance_runtime.sh
pg_ctl -D .runtime_pgdata stop
```
