# Docker deploy qo'llanma

Bu loyiha Django + PostgreSQL + OpenCV stackida ishlaydi. Production uchun eng sodda sxema:

- `web`: Django app
- `db`: PostgreSQL
- `caddy`: domenni ulaydi va SSL sertifikatni avtomatik oladi

## 1. DNS tayyorlash

Server IP manzilingizni oling va domen DNS panelida `A` record yarating.

- agar domen `example.com` bo'lsa: `A -> server_ip`
- agar subdomain `app.example.com` bo'lsa: `A -> server_ip`

DNS yangilanishi odatda bir necha daqiqadan bir necha soatgacha davom etadi.

## 2. Serverni tayyorlash

Ubuntu server bo'lsa, Docker va Compose plugin o'rnating:

```bash
sudo apt update
sudo apt install -y ca-certificates curl gnupg
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg
echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker $USER
```

Keyin serverga qayta kiring.

## 3. Projectni serverga yuborish

Project papkani serverga ko'chiring:

```bash
scp -r /local/path/task_face user@server_ip:/srv/task_face
```

Server ichida projectga kiring:

```bash
cd /srv/task_face
```

## 4. Env fayl tayyorlash

Namuna fayldan nusxa oling:

```bash
cp .env.example .env
```

`.env` ichida quyilarni to'g'rilang:

- `APP_DOMAIN=your-domain.com`
- `ACME_EMAIL=your-email@example.com`
- `SECRET_KEY=` kuchli random qiymat
- `POSTGRES_PASSWORD=` kuchli parol
- `ALLOWED_HOSTS=` domeningizni yozing
- `CSRF_TRUSTED_ORIGINS=` `https://domeningiz`
- `FACE_RECOGNITION_CAMERA_ID=` agar stream aniq bitta camera'ga tegishli bo'lsa shu ID ni yozing
- `FACE_ATTENDANCE_REQUIRE_MAPPED_CAMERA=True` qolsin. Xona mapping yo'q camera official attendance yozmaydi.
- `FACE_RECOGNITION_USE_CAMERA_ROI=True` va `FACE_RECOGNITION_OUTPUT_FPS=12` live streamni yengillashtiradi.

Muhim:

- `APP_DOMAIN` ichiga `https://` yozmang
- faqat domen yozing: `app.example.com`

## 5. Containerlarni ishga tushirish

```bash
docker compose up -d --build
```

Birinchi ishga tushishda:

- postgres ochiladi
- django migration ishlaydi
- static fayllar yig'iladi
- caddy SSL sertifikat oladi

## 6. Holatini tekshirish

```bash
docker compose ps
docker compose logs -f web
docker compose logs -f caddy
```

Agar hammasi to'g'ri bo'lsa, saytingiz:

- `https://your-domain.com`

da ochiladi.

## 7. Backup yoki eski data import qilish

Agar `backup.sql` ni import qilmoqchi bo'lsangiz:

```bash
docker compose exec web python manage.py import_backup_sql backup.sql --truncate
```

## 8. ArcFace embedding generatsiya qilish

Live recognition uchun asosiy qatlam `arcface_embedding` bo'lishi kerak.
`backup.sql` dagi eski `embedding` ni production recognition uchun ishlatmaslik tavsiya qilinadi.

Agar rasmlar papkalari project ichida bo'lsa:

```bash
docker compose exec web python manage.py generate_arcface_embeddings
```

Sifat auditini ko'rish uchun:

```bash
docker compose exec web python manage.py audit_attendance_setup
```

`FaceData.image` yo'llaridan to'g'ridan-to'g'ri repair qilish uchun:

```bash
docker compose exec web python manage.py sync_face_data_arcface_embeddings --only-missing
```

Hammasini qayta hisoblash kerak bo'lsa:

```bash
docker compose exec web python manage.py sync_face_data_arcface_embeddings --force
```

Kerak bo'lsa `sface` test uchun alohida generatsiya:

```bash
docker compose exec web python manage.py generate_new_embeddings
```

## 9. Update qilish

Yangi kod tashlangandan keyin:

```bash
docker compose up -d --build
```

## 10. Eng ko'p uchraydigan muammolar

`SSL chiqmayapti`

- domen `A` record server IP ga qaraganini tekshiring
- serverda `80` va `443` port ochiq bo'lsin

`Django form POST xato beryapti`

- `CSRF_TRUSTED_ORIGINS` noto'g'ri bo'lishi mumkin
- u yerda `https://domen` format bo'lishi kerak

`App db ga ulanmayapti`

- `POSTGRES_PASSWORD` va `DB_HOST=db` ekanini tekshiring
- `docker compose logs -f db`

`Kamera stream ochilmayapti`

- serverdan stream URL ochilishini tekshiring
- ba'zi kamera yoki stream URL lar tashqi serverdan blok bo'lishi mumkin

`Attendance noto'g'ri xonaga tushyapti`

- `auditorium_camera` mapping ni tekshiring
- mapping yo'q camera endi review-only ishlaydi va xona `Aniqlanmagan` bo'lib ko'rinadi
