# Deploy

To'liq production qo'llanma shu faylda:

- [PRODUCTION_DEPLOY_RUNBOOK.md](/Users/macbookm4pro/Desktop/task_face/PRODUCTION_DEPLOY_RUNBOOK.md)

Qisqa flow:

1. `.env` ni production qiymatlar bilan to'ldiring.
2. `scripts/prod_preflight.sh` ni ishlating.
3. `scripts/prod_up.sh` bilan `db + web + caddy` ni ko'taring.
4. `scripts/prod_import_backup.sh` bilan `backup.sql` ni restore qiling.
5. `scripts/prod_prepare_arcface.sh` bilan ArcFace embeddinglarni tayyorlang.
6. `scripts/prod_start_workers.sh` bilan kamera workerlarni yoqing.
