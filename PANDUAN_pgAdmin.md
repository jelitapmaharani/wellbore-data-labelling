# Panduan menjalankan proyek ini dengan pgAdmin (Windows)

Panduan ini untuk kamu sendiri (bahasa Indonesia). README.md berbahasa Inggris untuk rekruter.

## 0. Yang perlu ada di laptop
- **PostgreSQL + pgAdmin** (sudah ada).
- **Python 3.10 atau lebih baru**: unduh dari python.org. Saat instal, **centang "Add python.exe to PATH"**.
  Cek di Command Prompt: `python --version`.

## 1. Buat database di pgAdmin
1. Buka pgAdmin, masuk ke server PostgreSQL kamu (pakai password yang kamu buat waktu instal).
2. Klik kanan **Databases → Create → Database...**
3. Isi nama: `wellbore`, lalu **Save**.

## Cara termudah: JupyterLab
Kalau kamu biasa memakai JupyterLab, buka folder proyek di JupyterLab, lalu buka
**`notebooks/00_jalankan_langkah_demi_langkah.ipynb`**. Notebook itu menjalankan langkah 2 sampai 6 di bawah
satu sel demi satu sel, lengkap dengan penjelasan. Langkah 1 (membuat database di pgAdmin) tetap perlu dilakukan dulu.

Langkah 2 sampai 6 di bawah adalah cara alternatif lewat Command Prompt.

## 2. Siapkan Python
Buka **Command Prompt** di folder proyek (di File Explorer, ketik `cmd` di address bar folder `wellbore-labelling` lalu Enter), lalu jalankan satu per satu:

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

`venv` adalah "ruang" Python khusus proyek ini supaya library-nya tidak campur dengan proyek lain.
Kalau sudah aktif, di awal baris terminal muncul `(.venv)`.

## 3. Beri tahu Python cara masuk ke database
Ganti `PASSWORDKAMU` dengan password PostgreSQL kamu:

```bat
set DATABASE_URL=postgresql://postgres:PASSWORDKAMU@localhost:5432/wellbore
```

(Kalau pakai PowerShell: `$env:DATABASE_URL="postgresql://postgres:PASSWORDKAMU@localhost:5432/wellbore"`)
Perintah ini berlaku selama jendela terminal itu terbuka. Jangan tulis password di file yang di-upload ke GitHub.

## 4. Jalankan pipeline
```bat
python src\run_pipeline.py
```
Hasilnya kira-kira:
```
3. Loading raw CSV ...
Loaded 9894 rows into raw.wellbore (skipped 5 blank rows)
5. Labelling ...
Labelled 9894 wellbores (29682 labels); 63 review items -> output\review_queue.csv
```
Di akhir juga muncul hasil validasi pandas (`[OK  ]` artinya lulus, `[WARN]` artinya perlu dilihat manusia).
Langkah 8 dan 9 membaca file Excel `data/wellbore_documents.xlsx` dan PDF di `data/pdfs/`. Keduanya sudah ada di zip ini.
Kalau filenya tidak ada, langkah itu otomatis dilewati (tidak error).
Pipeline boleh dijalankan berulang kali; setiap kali dijalankan, tabel dibuat ulang dari nol.

## 5. Lihat hasilnya di pgAdmin
1. Di pgAdmin, klik kanan database `wellbore` → **Refresh**. Buka **Schemas**: sekarang ada `raw`, `clean`, dan `label`.
2. Klik kanan tabel mana saja → **View/Edit Data → First 100 Rows** untuk melihat isinya.
3. Klik database `wellbore` → menu **Tools → Query Tool**. Klik ikon folder (Open File) dan buka `sql\03_queries.sql`.
4. **Blok (highlight) satu query saja**, lalu tekan **F5**. pgAdmin hanya menjalankan bagian yang diblok.

Urutan belajar yang disarankan: baca `sql/01_schema.sql` (struktur tabel) → `sql/02_clean.sql` (aturan cleaning) →
`src/labeller.py` (aturan labelling) → coba query di `sql/03_queries.sql` dan ubah-ubah sendiri.

## 6. Jalankan tes
```bat
python -m pytest
```
Harus muncul `29 passed`.

## 6b. Buka notebook analisis (Jupyter)
Masih di terminal yang sama (dengan `(.venv)` dan `DATABASE_URL` sudah di-set):
```bat
jupyter notebook notebooks\01_analysis.ipynb
```
Browser akan terbuka. Jalankan sel satu per satu dengan **Shift + Enter**. Setiap sel menampilkan hasil atau grafik di bawahnya.

## 7. Upload ke GitHub
1. Di github.com klik **New repository**, nama misalnya `wellbore-data-labelling`, pilih **Public**, jangan centang "Add a README" (kita sudah punya), lalu **Create**.
2. Cara paling mudah: di halaman repo baru, klik **uploading an existing file**, lalu seret semua isi folder
   `wellbore-labelling` (kecuali folder `.venv` dan `__pycache__`), lalu **Commit changes**.
   **Jangan ikut upload file PDF/TXT di `data/pdfs/`**: itu laporan milik perusahaan minyak, cukup daftar link-nya
   (`data/pdfs/SOURCES.md`) yang di-upload. Kalau pakai GitHub Desktop, file `.gitignore` sudah otomatis mengecualikannya.
   Alternatif yang lebih rapi: pakai **GitHub Desktop** (Add existing repository → Publish).
3. Cek tampilan README di GitHub: diagram alurnya akan muncul otomatis.

## 8. Cara menceritakannya di CV / wawancara
Contoh baris di CV:
> **Wellbore Data Labelling Pipeline** (Python, pandas, PostgreSQL) — Loaded and cleaned 9,894 Norwegian offshore wellbore
> records with a full data-quality audit log and 12 pandas validation rules; extracted 10,569 well documents from an Excel
> export and classified them into 17 document types (94.5% by rules, the rest routed to human review); extracted text from
> PDF reports to check file name, cover title and wellbore consistency, flagging scanned files for OCR.

Poin untuk wawancara, dikaitkan dengan lowongan:
- *"Labelling with pre-defined terms"* → taksonomi tetap di `label_taxonomy.csv`, dan database menolak label di luar daftar.
- *"Consistency and accuracy of labels"* → setiap label menyimpan `rule_id`, dan data yang bertentangan masuk review queue.
- *"Extract and transform data from pdf, xls, csv"* → CSV: `load_raw.py` + `02_clean.sql`; Excel: `extract_documents_excel.py`; PDF: `extract_pdfs.py`.
- *"Labelling documents ... from a list of pre-defined terms"* → 17 jenis dokumen di `label_taxonomy.csv`, 5,5% yang tidak yakin masuk `document_review_queue.csv`.
- *"Python for data management, basic SQL on Postgres"* → `profile_and_validate.py` dan notebook: data diambil dengan SQL, diolah dan divalidasi dengan pandas, lalu hasilnya ditulis balik ke PostgreSQL.
- *"Attention to detail"* → contoh konkret: datum `61ED50`, koordinat 0.00, water depth 0 m di laut lepas, nama operator yang sama ditulis beda, kolom "Document size [MB]" yang ternyata berisi KB, nama sumur `0034/10-043S` di dalam PDF, dan file "geological report" yang sampulnya ternyata "End of Well Report".
- Pengetahuan domain: kenapa wildcat dan appraisal dibedakan, kenapa "shows" bukan discovery, kenapa perubahan nama Statoil → Equinor bukan error.
