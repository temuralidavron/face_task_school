# New embedding manual review report

Oxirgi generatsiyada `FaceData.embedding` eski fieldga tegilmadi, yangi vektorlar faqat `FaceData.new_embedding` ga yozildi.

## DB holati

| Metric | Count |
| --- | --- |
| `old_embedding_only` | 1555 |
| `new_embedding_only` | 1079 |
| `both_embeddings` | 0 |

## Manual tekshiruv kerak bo'lgan 1 ta papka

| Folder | Sabab |
| --- | --- |
| `11 sinf (extract.me)/11a/Bahromjonov Muhammadali` | Folder nomi DBdagi `11-A` studentlarga ishonchli match bermadi; rasm embeddinglari ham gallerydagi hech bir studentga kuchli o'xshamadi, shuning uchun xato studentga bog'lamaslik uchun yozilmagan. |

## Hali `NO_FACE` bo'lib turgan 5 ta rasm

| Image |
| --- |
| `10-sinflar (extract.me)/10 B/Исамухамедов Азизбек/photo_2026-02-05_17-13-40.jpg` |
| `10-sinflar (extract.me)/10Есинф укувчилари/Абдувахидов Абдусамир Шавкат угли/Рисунок5.png` |
| `10-sinflar (extract.me)/10Есинф укувчилари/Абдуллаев Икромжон Иззатулаевич/Рисунок5.png` |
| `11 sinf (extract.me)/11 G/Botiraliyev Fazliddin/photo_2026-02-05_13-11-07.jpg` |
| `11 sinf (extract.me)/11 G/Toxirov Amirxon/photo_2026-02-05_13-11-42.jpg` |

## Keyingi tavsiya

1. `Bahromjonov Muhammadali` uchun qaysi `Student` ekanini qo'lda tasdiqlash yoki bazada shu o'quvchi yo'qligini aniqlash.
2. 5 ta `NO_FACE` rasmni sifat/pozitsiya bo'yicha ko'zdan kechirish; kerak bo'lsa crop qilingan toza rasm bilan almashtirish.
3. `/camera/` sahifani ishga tushirib, live stream/webcam tanishni test qilish.
