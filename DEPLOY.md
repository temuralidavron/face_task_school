# Deploy

To'liq production qo'llanma shu faylda:

- [PRODUCTION_DEPLOY_RUNBOOK.md](/Users/macbookm4pro/Desktop/task_face/PRODUCTION_DEPLOY_RUNBOOK.md)

Qisqa flow:

1. `.env` ni production qiymatlar bilan to'ldiring.
2. `scripts/prod_preflight.sh` ni ishlating.
3. `scripts/prod_up.sh` bilan `db + web + nginx` ni ko'taring.
4. `scripts/prod_issue_cert.sh` bilan HTTPS sertifikatni oling.
5. Lokal tayyor DB bo'lsa `scripts/prod_export_backup.sh` bilan yangi `backup.sql` chiqaring.
6. `scripts/prod_import_backup.sh` bilan `backup.sql` ni restore qiling.
7. `scripts/prod_prepare_arcface.sh` bilan audit yoki kerak bo'lsa ArcFace embeddinglarni tayyorlang.
8. `scripts/prod_start_workers.sh` bilan kamera workerlarni yoqing.
