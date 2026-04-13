# Production Deploy Runbook

Bu qo'llanma `task_face` loyihasini production serverga professional tarzda tushirish uchun yozildi.
Stack:

- `db`: PostgreSQL
- `web`: Django + Gunicorn
- `nginx`: reverse proxy
- `certbot`: Let's Encrypt HTTPS sertifikatlari
- `worker_camN`: har kamera uchun alohida attendance worker

Bu deploy sxemasi `backup.sql` restore, `ArcFace` tayyorlash, kameralar workerlari va domen orqali tashqi ochishni bir joyda qoplaydi.

## 1. Tashqarida qilinadigan ishlar

Serverga kirishdan oldin quyilar tayyor bo'lsin:

1. Public server IP manzil tayyor bo'lsin.
2. Domen yoki subdomen tayyor bo'lsin.
3. DNS panelda `A` record server IP ga qarasin.
4. Server firewall'da `80/tcp` va `443/tcp` ochiq bo'lsin.
5. Agar Cloudflare ishlatsangiz, birinchi ishga tushirishda `DNS only` qilish tavsiya qilinadi.
6. Serverga quyilarni yuborishga tayyor bo'ling:
   - loyiha kodi
   - `backup.sql`
   - `ml_models/w600k_r50.onnx` ArcFace model fayli
   - rasm dataset papkalari: `10-sinflar (extract.me)` va `11 sinf (extract.me)` agar ArcFace ni qayta tayyorlash kerak bo'lsa

## 2. Serverda kerak bo'ladigan dasturlar

Ubuntu 22.04 yoki 24.04 tavsiya qilinadi.

Kerakli paketlar:

```bash
sudo apt update
sudo apt install -y ca-certificates curl gnupg rsync
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker "$USER"
```

Shundan keyin SSH sessiyani uzib, qayta kiring.

Tekshiruv:

```bash
docker --version
docker compose version
```

## 3. Loyihani serverga yuklash

Serverda target papka:

```bash
sudo mkdir -p /srv/task_face
sudo chown -R "$USER":"$USER" /srv/task_face
```

Lokal kompyuterdan yuborish:

```bash
rsync -av --progress /local/path/task_face/ user@SERVER_IP:/srv/task_face/
```

Server ichida:

```bash
cd /srv/task_face
```

## 4. Production `.env` tayyorlash

Namuna fayldan nusxa oling:

```bash
cp .env.example .env
```

`.env` ichida kamida quyilarni to'g'rilang:

```bash
APP_DOMAIN=attendance.example.com
ACME_EMAIL=admin@example.com

SECRET_KEY=uzun-random-maxfiy-kalit
DEBUG=False
ALLOWED_HOSTS=127.0.0.1,localhost,testserver,attendance.example.com
CSRF_TRUSTED_ORIGINS=https://attendance.example.com

POSTGRES_DB=face_db
POSTGRES_USER=face_user
POSTGRES_PASSWORD=kuchli-maxfiy-parol
DB_HOST=db
DB_PORT=5432

CAMERA_STREAM_BASE_URL=https://edu-api.devel.uz
ATTENDANCE_CAMERA_IDS=1,2,3,4,5,6,7,8,9,10,11

FACE_RECOGNITION_BACKEND=arcface
FACE_RECOGNITION_ARCFACE_THRESHOLD=0.35
FACE_RECOGNITION_SFACE_THRESHOLD=0.45
FACE_ATTENDANCE_WRITE_ENABLED=True
FACE_ATTENDANCE_REQUIRE_MAPPED_CAMERA=True
FACE_ATTENDANCE_WRITE_COOLDOWN_SECONDS=120
FACE_ATTENDANCE_LATE_GRACE_MINUTES=5

GUNICORN_WORKERS=2
GUNICORN_THREADS=4
GUNICORN_TIMEOUT=300
```

Muhim eslatmalar:

1. `APP_DOMAIN` ga `https://` yozmang.
2. `ALLOWED_HOSTS` va `CSRF_TRUSTED_ORIGINS` domen bilan mos bo'lsin.
3. `FACE_ATTENDANCE_REQUIRE_MAPPED_CAMERA=True` qolsin. Mapping yo'q kamera official attendance yozmaydi.
4. `ATTENDANCE_CAMERA_IDS` faqat worker service mavjud kameralar bilan mos bo'lsin.

## 5. Preflight tekshiruv

Scriptlarni executable qiling:

```bash
chmod +x scripts/prod_*.sh
```

Preflight:

```bash
./scripts/prod_preflight.sh
```

Bu bosqich quyilarni tekshiradi:

1. `docker` va `docker compose`
2. `.env` mavjudligi
3. production qiymatlar to'ldirilgani
4. `backup.sql`
5. dataset papkalari
6. ArcFace model fayllari
7. `docker compose` konfiguratsiyasi

## 6. Core servislarni ko'tarish

`db + web + nginx` ni yoqing:

```bash
./scripts/prod_up.sh
```

Manual variant:

```bash
docker compose up -d --build --remove-orphans db web nginx
```

Tekshiruv:

```bash
docker compose ps
curl -I http://127.0.0.1:8000/health/
```

Kutilyotgan holat:

1. `db` healthy
2. `web` healthy
3. `nginx` running

## 6.1. HTTPS sertifikat olish

DNS `school.new-project.uz -> 95.46.96.149` ko'rsatib bo'lingach sertifikat oling:

```bash
./scripts/prod_issue_cert.sh
```

Manual variant:

```bash
docker compose run --rm certbot certonly --webroot -w /var/www/certbot -d "$APP_DOMAIN" --email "$ACME_EMAIL" --agree-tos --no-eff-email
docker compose restart nginx
```

Keyin tekshiring:

```bash
curl -I https://school.new-project.uz/health/
```

## 7. Tavsiya: lokal tayyor DB'dan yangi backup chiqarish

Agar lokal docker bazada attendance, mapping, ArcFace embeddinglar va boshqa tayyor ma'lumotlar bo'lsa, serverga eski dump emas, yangi dump yuborish yaxshiroq:

```bash
./scripts/prod_export_backup.sh backup.sql
```

Shundan keyin shu faylni serverga olib o'ting.

## 8. `backup.sql` restore qilish

Toza restore tavsiya qilinadi:

```bash
./scripts/prod_import_backup.sh backup.sql --truncate
```

Agar mavjud production ma'lumotni saqlamoqchi bo'lsangiz:

```bash
./scripts/prod_import_backup.sh backup.sql --no-truncate
```

Manual variant:

```bash
docker compose run --rm -v "$PWD/backup.sql:/tmp/backup.sql:ro" web manage import_backup_sql /tmp/backup.sql --truncate
```

## 9. ArcFace tayyorlash

Agar restore qilingan `backup.sql` ichida `arcface_embedding` allaqachon tayyor bo'lsa, avval faqat audit qiling:

```bash
./scripts/prod_prepare_arcface.sh audit
```

Runtime recognition uchun `ml_models/w600k_r50.onnx` serverda bo'lishi shart.

Embeddinglar yetishmasa audit:

```bash
./scripts/prod_prepare_arcface.sh audit
```

Ko'p holatda birinchi tavsiya:

```bash
./scripts/prod_prepare_arcface.sh sync-missing
```

Bu `FaceData.image` yo'llari mavjud bo'lsa, `arcface_embedding` bo'sh yozuvlarni to'ldiradi.

Agar auditdan keyin hali coverage to'liq bo'lmasa va dataset papkalari to'liq bo'lsa:

```bash
./scripts/prod_prepare_arcface.sh dataset-match
```

Hammasini to'liq qayta hisoblash kerak bo'lsa:

```bash
./scripts/prod_prepare_arcface.sh force-sync
```

## 10. Workerlarni ishga tushirish

`.env` ichidagi `ATTENDANCE_CAMERA_IDS` bo'yicha workerlarni yoqing:

```bash
./scripts/prod_start_workers.sh
```

Faqat ayrim kameralarni yoqmoqchi bo'lsangiz:

```bash
./scripts/prod_start_workers.sh 1,2,8,11
```

Manual variant:

```bash
docker compose --profile attendance up -d worker_cam1 worker_cam2 worker_cam3 worker_cam4 worker_cam5 worker_cam6 worker_cam7 worker_cam8 worker_cam9 worker_cam10 worker_cam11
```

Workerlarni to'xtatish:

```bash
./scripts/prod_stop_workers.sh
```

Butun stackni to'xtatish:

```bash
./scripts/prod_down.sh
```

## 11. Live tekshiruv

Holat:

```bash
./scripts/prod_status.sh
```

Loglar:

```bash
docker compose logs -f web
docker compose logs -f nginx
docker compose logs -f worker_cam8
```

Ochib tekshiriladigan URL'lar:

```text
https://YOUR_DOMAIN/health/
https://YOUR_DOMAIN/camera/monitor/?backend=arcface&camera_id=8
https://YOUR_DOMAIN/attendance/
```

Kutilyotgan natija:

1. `health/` -> `{"status":"ok","database":"ok"}`
2. monitor sahifada kamera grid chiqadi
3. tanlangan kamerada `AI Recognition Feed` va `Original Camera Preview` bor
4. worker loglarda heartbeat ko'rinadi
5. tanilgan odam attendance jadvaliga tushadi

## 12. DNS va SSL muammolari bo'lsa

`https://` ochilmasa tekshiring:

1. `A` record to'g'ri IP ga qaraganmi
2. `80` va `443` port ochiqmi
3. `APP_DOMAIN` to'g'rimi
4. `ACME_EMAIL` to'g'rimi
5. `docker compose logs -f nginx`
6. `./scripts/prod_issue_cert.sh` muvaffaqiyatli o'tganmi

## 13. Attendance yozilmasa tekshiruv

Quyilarni tekshiring:

```bash
docker compose run --rm web manage audit_attendance_setup
docker compose logs -f worker_cam8
```

Ko'p uchraydigan sabablar:

1. `arcface_embedding` to'liq tayyor emas
2. `auditorium_camera` mapping yo'q
3. `Schedule` da shu xona va shu vaqtga mos dars topilmadi
4. stream serverdan ochilmayapti
5. tanilgan odam `Unknown` bo'lib qolmoqda

## 13. Yangilash tartibi

Yangi kod kelganda:

```bash
cd /srv/task_face
git pull
./scripts/prod_up.sh
./scripts/prod_issue_cert.sh
./scripts/prod_stop_workers.sh
./scripts/prod_start_workers.sh
```

Agar migration yoki embedding logikasi o'zgargan bo'lsa:

```bash
./scripts/prod_prepare_arcface.sh sync-missing
```

## 14. Qo'shimcha kameralar qo'shish

Masalan `43`, `56`, `59`, `61`, `69` keyin qo'shilsa:

1. `docker-compose.yml` ichiga `worker_cam43`, `worker_cam56` va hokazo service qo'shing.
2. `.env` dagi `ATTENDANCE_CAMERA_IDS` ni yangilang.
3. DB ichida `camera`, `auditorium`, `auditorium_camera`, `schedule` mapping tayyor bo'lsin.
4. Keyin:

```bash
./scripts/prod_start_workers.sh 43,56,59,61,69
```

## 15. Birinchi production ishga tushirish uchun eng to'g'ri ketma-ketlik

```bash
cd /srv/task_face
cp .env.example .env
nano .env
chmod +x scripts/prod_*.sh
./scripts/prod_preflight.sh
./scripts/prod_up.sh
./scripts/prod_issue_cert.sh
./scripts/prod_import_backup.sh backup.sql --truncate
./scripts/prod_prepare_arcface.sh sync-missing
./scripts/prod_prepare_arcface.sh audit
./scripts/prod_start_workers.sh
./scripts/prod_status.sh
```

Shundan keyin browserdan:

```text
https://YOUR_DOMAIN/camera/monitor/?backend=arcface&camera_id=8
https://YOUR_DOMAIN/attendance/
```

ochib live tekshiruv qilinadi.
