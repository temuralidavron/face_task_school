# Boss Quickstart

Eng oson yo'l:

```bash
./RUN_DEMO.sh
```
<!-- cd task_face
./RUN_DEMO.sh -->


## Ishlashidan oldin

Quyidagilar repo ichida bor bo'lishi kerak:

- `backup.sql`
- `ml_models/face_detection_yunet_2023mar.onnx`
- `ml_models/w600k_r50.onnx`

Kompyuterda quyidagilar o'rnatilgan bo'lishi kerak:

- `Docker Desktop`
- `docker compose`

## `RUN_DEMO.sh` nima qiladi

Bu bitta script avtomatik ravishda:

1. `.env` bo'lmasa `.env.example` dan yaratadi
2. local demo uchun kerakli env qiymatlarni to'g'rilaydi
3. `db` va `web` containerlarni ko'taradi
4. `backup.sql` ni restore qiladi
5. workerlarni ishga tushiradi
6. oxirida ochiladigan URL'larni chiqaradi

## Ochib ko'rish

- Attendance:
  - `http://127.0.0.1:8000/attendance/`
- Monitor:
  - `http://127.0.0.1:8000/camera/monitor/?backend=arcface`
- Health:
  - `http://127.0.0.1:8000/health/`

## To'xtatish

```bash
docker compose down
```

## Agar xato chiqsa

```bash
docker compose ps
docker compose logs --tail=100 web
docker compose logs --tail=100 worker_cam1
```
