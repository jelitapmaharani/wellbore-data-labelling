# Penjelasan Sederhana Proyek Ini (untuk pemula)

Dokumen ini menjelaskan proyek dari nol, tanpa menganggap kamu sudah paham pemrograman.
Baca pelan-pelan, satu bagian sehari pun tidak apa-apa.

---

## Bagian 0. Gambaran besarnya dulu

Bayangkan kamu menerima **satu kardus berisi 9.894 kartu data sumur** dari Norwegia.
Kartunya berantakan: ada yang kosong, ada yang salah ketik, ada yang nama perusahaannya ditulis beda-beda.

Proyek ini melakukan 5 hal, persis seperti yang akan kamu kerjakan di Viridien:

| Langkah | Analogi | File |
|---|---|---|
| 1. **Load** (memasukkan) | Pindahkan semua kartu dari kardus ke lemari arsip, apa adanya | `src/load_raw.py` |
| 2. **Clean** (membersihkan) | Perbaiki kartu yang salah, dan catat setiap perbaikan di buku catatan | `sql/02_clean.sql` |
| 3. **Label** (memberi label) | Tempel stiker kategori di setiap kartu, pakai daftar stiker yang sudah ditentukan | `src/labeller.py` |
| 4. **Validasi** (memeriksa) | Periksa ulang semua kartu dengan daftar aturan, dan tandai yang aneh | `src/profile_and_validate.py` (pandas) |
| 4b. **Dokumen** (Excel + PDF) | Baca daftar 10.569 dokumen dan beberapa laporan PDF, lalu beri label jenis dokumen | `src/extract_documents_excel.py`, `src/extract_pdfs.py` |
| 5. **Query dan analisis** (bertanya) | Ajukan pertanyaan ke lemari arsip, misalnya "berapa sumur yang menemukan minyak?", lalu buat grafik | `sql/03_queries.sql`, `notebooks/01_analysis.ipynb` |

`src/run_pipeline.py` adalah "tombol start" yang menjalankan langkah 1 sampai 4 berurutan. Langkah 5 kamu jalankan sendiri di pgAdmin dan Jupyter.
**Pipeline** artinya rangkaian langkah yang dijalankan berurutan, seperti jalur pabrik.

---

## Bagian 1. Istilah dasar

- **Database (basis data)**: lemari arsip digital. Di proyek ini kita pakai **PostgreSQL**.
- **pgAdmin**: aplikasi untuk *melihat* dan *mengatur* lemari arsip itu. PostgreSQL = lemarinya, pgAdmin = jendela untuk melihat isinya.
- **Tabel**: satu laci di lemari. Bentuknya seperti sheet Excel: ada **kolom** (judul, misal `operator`) dan **baris** (satu sumur = satu baris).
- **Schema**: rak yang berisi beberapa laci. Kita punya 3 rak:
  - `raw` = data mentah, persis seperti dari file CSV (tidak diubah sama sekali)
  - `clean` = data yang sudah dibersihkan
  - `label` = label/kategori untuk setiap sumur
- **CSV**: file teks seperti Excel versi sederhana. Kolomnya dipisah tanda tertentu. File kita memakai titik koma `;`.
- **SQL**: bahasa untuk "berbicara" dengan database. Contoh: `SELECT * FROM clean.wellbore;` artinya "tampilkan semua isi tabel wellbore di rak clean".
- **Python**: bahasa pemrograman umum. Di sini dipakai untuk membaca file CSV dan menjalankan aturan labelling.
- **NULL**: artinya "tidak diketahui / kosong". Ini **berbeda** dari angka 0 atau teks kosong `''`. Ini penting nanti.

Kenapa pakai rak `raw` terpisah? Supaya data asli **tidak pernah hilang**. Kalau ada kesalahan saat cleaning, kita selalu bisa kembali ke data asli. Ini kebiasaan baik di dunia data.

---

## Bagian 2. Membuat struktur lemari: `sql/01_schema.sql`

Sebelum memasukkan data, kita harus membuat laci-lacinya dulu. Contoh satu potongan:

```sql
CREATE TABLE clean.dq_log (
    log_id          SERIAL PRIMARY KEY,
    wellbore_name   TEXT,
    column_name     TEXT NOT NULL,
    issue_type      TEXT NOT NULL,
    original_value  TEXT,
    new_value       TEXT
);
```

Artinya: "Buat tabel bernama `dq_log` di rak `clean`, dengan kolom-kolom ini."

- `TEXT` = isinya tulisan. `DATE` = tanggal. `NUMERIC` = angka desimal. `BOOLEAN` = ya/tidak (true/false).
- `NOT NULL` = kolom ini **wajib** diisi.
- `PRIMARY KEY` = kolom yang nilainya **unik**, seperti NIK di KTP. Tidak boleh ada dua yang sama.
  Di tabel sumur, primary key-nya adalah `wellbore_name` (setiap sumur punya nama unik).
- `SERIAL` = nomor urut otomatis 1, 2, 3, ...
- `REFERENCES` / `FOREIGN KEY` = "kolom ini harus cocok dengan isi tabel lain".
  Contoh: label yang ditempel ke sumur **harus** ada di daftar taksonomi. Kalau Python mencoba menempel label `MINYAK_BANYAK` yang tidak ada di daftar, database akan **menolak**. Ini cara database menjaga konsistensi, sama seperti di pekerjaan labelling: hanya boleh pakai istilah dari daftar.

Di awal file ada `DROP SCHEMA IF EXISTS ... CASCADE;` artinya "kalau rak ini sudah ada, hapus dulu beserta isinya". Jadi setiap kali pipeline dijalankan, semuanya dibangun ulang dari nol. Aman dijalankan berkali-kali.

---

## Bagian 3. Memasukkan data mentah: `src/load_raw.py` (Python)

Yang dilakukan file ini, dalam bahasa manusia:

1. Buka file CSV.
2. Cek baris judul (header): apakah kolomnya sesuai harapan? Kalau tidak, **berhenti** dan beri tahu. (Lebih baik gagal dengan jelas daripada diam-diam salah.)
3. Baca baris demi baris. Baris yang benar-benar kosong (ada 5 di akhir file) **dilewati** dan dicatat nomornya.
4. Masukkan semua baris ke tabel `raw.wellbore`, **tanpa mengubah isinya**.

Konsep Python yang dipakai:

```python
with open(csv_path, encoding="utf-8-sig", newline="") as f:
    reader = csv.reader(f, delimiter=";")
```
- `open(...)` = membuka file. `with` = setelah selesai, file otomatis ditutup.
- `encoding="utf-8-sig"` = file kita punya karakter tak terlihat di awal (namanya BOM). `-sig` membuangnya, supaya nama kolom pertama tidak jadi aneh.
- `delimiter=";"` = kasih tahu Python bahwa pemisah kolomnya titik koma.

```python
for line_no, values in enumerate(reader, start=2):
    if not any(v.strip() for v in values):
        blank_lines.append(line_no)
        continue
```
- `for ... in ...` = **perulangan**: lakukan hal yang sama untuk setiap baris.
- `if not any(...)` = "kalau tidak ada satu pun kolom yang berisi", berarti baris kosong.
- `continue` = lewati baris ini, lanjut ke baris berikutnya.

`src/db.py` hanya berisi cara menyambung ke database (alamat, user, password), supaya semua file lain tidak perlu menulisnya ulang.

---

## Bagian 4. Membersihkan data: `sql/02_clean.sql` (SQL)

Aturan emas di file ini: **jangan pernah mengubah data diam-diam.** Setiap perbaikan dicatat dulu di `clean.dq_log` (dq = *data quality*), baru diterapkan.

Masalah yang ditemukan dan alasannya:

| Masalah | Contoh | Kenapa diperbaiki |
|---|---|---|
| Teks kosong `''` | kolom `field` kosong | Diubah jadi `NULL` supaya database tahu ini "tidak diketahui" |
| Koordinat `0.00` | sumur `9/2-U-1` | Laut Norwegia tidak mungkin berada di koordinat 0. Ini angka pengganti, jadi diubah ke `NULL` |
| Zona UTM `0` | | Zona UTM dimulai dari 1, jadi 0 tidak valid |
| Salah ketik datum `61ED50` | | Seharusnya `ED50` (datum geodetik Eropa 1950) |
| Kedalaman air `0 m` | | Sumur lepas pantai pasti ada airnya. 0 berarti tidak tercatat |
| Nama operator beda tulisan | `Pertra AS (OLD)` vs `(old)` | Perusahaan sama, ditulis beda. Disatukan |

Kenapa 0 harus jadi NULL? Contoh: kalau kita hitung **rata-rata kedalaman air** dan 236 sumur tercatat 0 m, rata-ratanya jadi **lebih dangkal dari kenyataan**. Dengan NULL, database otomatis tidak mengikutkannya dalam rata-rata.

Catatan penting soal operator: **Statoil → Equinor bukan kesalahan**, itu ganti nama perusahaan. Jadi nama aslinya tetap disimpan, dan kita tambahkan kolom `operator_group` untuk mengelompokkan perusahaan yang satu garis keturunan (daftarnya di `taxonomy/operator_map.csv`, bisa kamu buka di Excel).

Konsep SQL yang dipakai:

```sql
INSERT INTO clean.dq_log (wellbore_name, column_name, issue_type, original_value, new_value)
SELECT wellbore_name, 'geodetic_datum', 'TYPO_FIXED', geodetic_datum, 'ED50'
FROM raw.wellbore
WHERE geodetic_datum ~ '^\d+ED50$';
```
- `SELECT ... FROM ... WHERE ...` = "ambil kolom ini, dari tabel ini, yang memenuhi syarat ini".
- `INSERT INTO ... SELECT ...` = "masukkan hasil pencarian itu ke tabel lain".
- `~ '^\d+ED50$'` = pola teks (*regular expression*): "diawali angka, lalu ED50". Jadi menangkap `60ED50` dan `61ED50`.

```sql
NULLIF(r.water_depth::numeric, 0)
```
- `::numeric` = ubah teks jadi angka.
- `NULLIF(x, 0)` = "kalau x sama dengan 0, jadikan NULL; kalau tidak, biarkan".

```sql
CASE WHEN r.geodetic_datum ~ '^\d+ED50$' THEN 'ED50' ELSE r.geodetic_datum END
```
- `CASE WHEN ... THEN ... ELSE ... END` = "kalau ... maka ..., selain itu ...". Seperti rumus `IF` di Excel.

```sql
TO_DATE(NULLIF(r.entered_date, ''), 'DD.MM.YYYY')
```
- Mengubah teks `20.03.1989` menjadi tanggal sungguhan. Setelah jadi tanggal, kita bisa menghitung tahun, dekade, dan lain-lain.

Hasilnya bisa kamu lihat ringkasannya di `output/dq_summary.csv`.

---

## Bagian 5. Memberi label: `taxonomy/label_taxonomy.csv` + `src/labeller.py`

Ini bagian yang **paling mirip pekerjaan magang nanti**.

**Taksonomi** = daftar label resmi yang boleh dipakai, beserta definisinya. Ada 3 jenis label (*label set*):

1. `well_category` = jenis sumur: wildcat, appraisal, produksi, injeksi, observasi, CCS, geoteknik, ilmiah, pilot, atau tidak terklasifikasi.
2. `hc_outcome` = hasil hidrokarbon: minyak, gas, minyak+gas, hanya shows, kering (dry), air, CO2, tidak berlaku, tidak diketahui.
3. `lifecycle` = status sumur: aktif, ditangguhkan (suspended), ditutup sementara, ditinggalkan (abandoned), direklasifikasi, batal/direncanakan, tidak diketahui.

`src/labeller.py` berisi **aturan** (*rule-based*) untuk memilih label. Contoh:

```python
def label_hc_outcome(content):
    c = (content or "").upper()
    if not c:
        return "UNKNOWN", "HC99_NO_CONTENT"
    if c == "OIL":
        return "OIL", "HC02_OIL"
    if "SHOWS" in c:
        return "SHOWS_ONLY", "HC04_SHOWS"
    ...
```
- `def` = membuat **fungsi**, yaitu "resep" yang bisa dipakai berulang. Masuk: isi kolom `content`. Keluar: label + kode aturan.
- `(content or "")` = kalau content kosong (None), anggap teks kosong supaya tidak error.
- `.upper()` = ubah jadi huruf besar, supaya `oil` dan `OIL` dianggap sama.
- `return` = kembalikan hasilnya.

Kenapa setiap label menyimpan **kode aturan** (`rule_id`, misal `HC02_OIL`)? Supaya kalau ada yang bertanya "kenapa sumur ini dilabel OIL?", jawabannya bisa dilacak. Di pekerjaan labelling, ini sama dengan **mengikuti guideline** dan bisa menjelaskan keputusanmu.

Pengetahuan geosains yang dipakai di sini (dan bagus untuk diceritakan saat wawancara):
- **Wildcat vs appraisal**: wildcat menguji prospek baru; appraisal menilai penemuan yang sudah ada.
- **Shows bukan discovery**: shows hanya jejak hidrokarbon, belum akumulasi yang bisa diproduksi.

### Review queue (antrean periksa manual)

Tidak semua data bisa dilabel dengan yakin. Fungsi `review_checks` mencari data yang **saling bertentangan**, misalnya:
- Ditandai sebagai *discovery* (penemuan), tapi isinya hanya air.
- Tipe sumur `OTHER` tapi tujuannya `APPRAISAL` (seharusnya tipe EXPLORATION).
- Sumur eksplorasi sudah selesai dibor, tapi hasilnya tidak dicatat.

Ada 63 sumur seperti ini. Mereka **tidak dipaksa** diberi keputusan, tapi dimasukkan ke `output/review_queue.csv` lengkap dengan link FactPages-nya, supaya manusia bisa memeriksa sumbernya. Ini namanya *human-in-the-loop*: mesin mengerjakan yang jelas, manusia memutuskan yang meragukan.

`src/label_wellbores.py` hanya menjalankan aturan di atas untuk 9.894 sumur dan menyimpan hasilnya ke database.

---

## Bagian 6. Bertanya ke database: `sql/03_queries.sql`

Ada 11 contoh pertanyaan. Tiga konsep terpenting:

**a. Menghitung per kelompok (`GROUP BY`)**
```sql
SELECT main_area, COUNT(*) AS wellbores
FROM clean.wellbore
GROUP BY main_area;
```
"Untuk setiap area, hitung jumlah sumurnya." Mirip **Pivot Table** di Excel.

**b. Menggabungkan dua tabel (`JOIN`)**
```sql
SELECT w.wellbore_name, l.label
FROM clean.wellbore w
JOIN label.wellbore_label l ON l.wellbore_name = w.wellbore_name;
```
"Pasangkan data sumur dengan labelnya, berdasarkan nama sumur yang sama." Mirip **VLOOKUP** di Excel.
`w` dan `l` hanya nama pendek (alias) supaya tidak perlu menulis nama tabel panjang-panjang.

**c. Menghitung dengan syarat (`FILTER`)**
```sql
COUNT(*) FILTER (WHERE is_discovery)
```
"Hitung hanya yang merupakan penemuan." Mirip `COUNTIF` di Excel.

Contoh hasil: tingkat keberhasilan sumur wildcat di **Barents Sea 48,1%**, Norwegian Sea 44,1%, North Sea 41,9%.

Latihan yang disarankan: buka query di pgAdmin, jalankan, lalu **ubah sedikit** (ganti `'WILDCAT'` jadi `'APPRAISAL'`, ganti urutan `ORDER BY`), lalu lihat bagaimana hasilnya berubah. Cara belajar SQL paling cepat adalah mengubah query yang sudah jalan.

---

## Bagian 6b. Python + SQL bersama: pandas (`src/profile_and_validate.py` dan notebook)

**pandas** adalah library Python untuk mengolah tabel. Satu tabel di pandas disebut **DataFrame**, bayangkan saja sebagai sheet Excel yang bisa diatur dengan kode.

Pembagian kerjanya:
- **SQL** = mengambil data dari lemari arsip (database), menyaring dan menghitung.
- **pandas** = mengolah hasilnya di Python: membandingkan, memeriksa, membuat grafik.

### a. Mengambil data dari PostgreSQL ke pandas
```python
clean = pd.read_sql("SELECT * FROM clean.wellbore", engine)
```
"Jalankan query SQL ini, dan simpan hasilnya sebagai DataFrame bernama `clean`." `engine` adalah sambungan ke database (dibuat dengan library **SQLAlchemy**).

### b. Profiling: memotret kondisi data
Fungsi `profile()` membuat ringkasan setiap kolom: tipe datanya, berapa persen yang kosong, berapa nilai unik.
Ini dilakukan untuk data **mentah** dan data **bersih**, lalu keduanya dibandingkan (`output/profile_raw_vs_clean.csv`). Contoh hasilnya:

| kolom | tipe mentah | tipe bersih | % kosong mentah | % kosong bersih |
|---|---|---|---|---|
| water_depth_m | teks | angka | 0,0 | 2,4 |
| entered_date | teks | tanggal | 6,0 | 6,0 |

Baris `water_depth_m` membuktikan efek cleaning: di data mentah tidak ada yang kosong, karena kedalaman yang tidak diketahui ditulis `0`. Setelah dibersihkan, 2,4% jadi kosong (NULL), dan itu memang lebih jujur.

Konsep pandas yang dipakai:
- `df[col].isna().mean()` = proporsi nilai kosong di kolom itu (Benar = 1, Salah = 0, lalu dirata-rata).
- `df[col].nunique()` = jumlah nilai yang berbeda.
- `df.merge(...)` = menggabungkan dua tabel berdasarkan kolom yang sama (sama seperti `JOIN` di SQL / VLOOKUP di Excel).

### c. Validasi: memeriksa data dengan aturan
Ada 12 aturan. Setiap aturan menghasilkan kolom Benar/Salah: **Benar = baris ini gagal**. Contoh:
```python
clean["completed_date"] < clean["entered_date"]
```
"Tandai sumur yang tanggal selesainya lebih awal dari tanggal mulainya" (tidak mungkin).

- **ERROR** = nilai yang mustahil (harus 0). Hasilnya: semua 10 aturan ERROR lulus.
- **WARNING** = nilai yang mungkin, tapi aneh. Contoh: 62 sumur kedalaman totalnya lebih kecil dari kedalaman air. Ternyata 60 di antaranya sumur soil drilling (pengeboran tanah dangkal), yang kedalamannya kemungkinan diukur dari dasar laut, bukan dari lantai rig. Ini contoh bagus untuk wawancara: **data yang "aneh" belum tentu salah, perlu pengetahuan geosains untuk menilainya.**

Hasil validasi disimpan ke CSV dan juga **ditulis balik ke PostgreSQL** dengan satu baris:
```python
failures.to_sql("validation_result", engine, schema="clean", if_exists="replace", index=False)
```
Jadi alurnya lengkap: SQL → pandas → kembali ke SQL.

### d. Notebook analisis (`notebooks/01_analysis.ipynb`)
**Jupyter notebook** adalah dokumen yang berisi potongan kode, hasilnya, grafik, dan penjelasan dalam satu halaman. Bagus untuk portofolio karena rekruter bisa melihat hasilnya langsung di GitHub tanpa menjalankan apa pun.

Isinya:
1. Ambil data sumur dan label dengan SQL.
2. Ubah tabel label dari bentuk "panjang" (3 baris per sumur) ke bentuk "lebar" (1 baris per sumur, 3 kolom label) dengan `pivot`, lalu gabungkan dengan `merge`.
3. Grafik jumlah sumur per tahun, tingkat keberhasilan wildcat per dekade, dan hasil sumur eksplorasi.
4. Satu pertanyaan dijawab dua cara: dengan SQL dan dengan pandas, hasilnya sama. Aturan praktisnya: saring dan hitung di **SQL** kalau datanya besar, olah dan buat grafik di **pandas**.

---

## Bagian 6c. Ekstraksi dari Excel dan PDF, lalu labelling dokumen

Ini bagian yang **paling mirip pekerjaan harian di Viridien**: menerima banyak dokumen, lalu memberi setiap dokumen satu jenis dari daftar resmi.

### a. Taksonomi jenis dokumen
Di `taxonomy/label_taxonomy.csv` sekarang ada 17 jenis dokumen (`document_type`), misalnya:
`COMPLETION_REPORT` (laporan akhir sumur), `DRILLING_REPORT` (laporan pengeboran), `WELL_TEST` (DST / uji sumur),
`PVT_FLUID` (analisis fluida, termasuk PVT yang disebut di lowongan), `CORE_ANALYSIS` (analisis core), `GEOCHEMISTRY`,
`BIOSTRATIGRAPHY`, dan `UNCLASSIFIED` (tidak ada aturan yang cocok, perlu manusia).

### b. Excel: daftar 10.569 dokumen (`src/extract_documents_excel.py`)
1. **Baca Excel** dengan `pd.read_excel(...)`. Kodenya mencari baris judul kolom (yang sel pertamanya "Wellbore"), karena file export kadang diawali judul atau baris kosong.
2. **Rapikan**: hapus spasi berlebih, hapus duplikat, ubah ukuran file jadi angka, ubah tanggal jadi tanggal.
3. **Beri label** dari nama dokumen dengan `label_from_name()` di `src/document_labeller.py`.
4. **Simpan ke PostgreSQL** (`clean.document` dan `label.document_label`) dengan `df.to_sql(...)`, lalu hubungkan ke tabel sumur lewat **NPDID** (nomor ID sumur dari Sodir).

Cara aturan nama bekerja: nama seperti `5192_1_2_2_Core-Report` dinormalkan dulu jadi `5192 1 2 2 CORE REPORT` (huruf besar, tanda `_` dan `-` jadi spasi), lalu dicek ke daftar kata kunci **dari atas ke bawah. Aturan pertama yang cocok yang menang.** Urutan ini penting:
`DRILLING_COMPLETION_REPORT` harus kena aturan "DRILLING" dulu, sebelum aturan umum "COMPLETION REPORT".

Aturannya saya buat dengan melihat nama-nama yang benar-benar ada di file, dan ternyata berantakan: `COMPLETIONLOG` tanpa spasi, bahasa Norwegia (*petrofysisk evaluering* = evaluasi petrofisika, *kjerne* = core), bahkan bahasa Prancis. Hasilnya 94,5% dokumen berhasil dilabel otomatis, dan 578 sisanya (5,5%) masuk `output/document_review_queue.csv` untuk dilabel manusia. **Ini persis alur kerja tim labelling: mesin mengerjakan yang jelas, manusia yang sulit.**

Temuan detail yang bagus untuk wawancara: judul kolom di Excel tertulis **"Document size [MB]"**, tapi isinya ternyata **KB**. Buktinya: file `1382_2.pdf` tertulis 3408, padahal file yang kamu unduh berukuran 3,4 MB. Jadi kolomnya saya simpan sebagai `size_kb`.

Pertanyaan yang bisa dijawab dengan SQL setelah dokumen terhubung ke sumur (`sql/03_queries.sql`, Q12 sampai Q15):
- Sumur discovery mana yang punya laporan PVT? (18 sumur)
- Sumur eksplorasi mana yang belum punya completion report? (1.081 dari 2.150)

### c. PDF: membaca isi laporan (`src/extract_pdfs.py`)
Library **pdfplumber** mengambil teks dari setiap halaman PDF. Untuk setiap file, ada 4 pemeriksaan:

1. **Apakah PDF ini hasil scan?** Kalau hampir tidak ada teks (kurang dari 40 huruf per halaman), berarti isinya gambar hasil scan, dan ditandai `needs_ocr` (perlu OCR, yaitu teknologi untuk "membaca" tulisan dari gambar). Contoh: `1382_01_WDSS_General_Information.pdf`.
2. **Apakah nama sumurnya benar ada di dalam teks?** Nama sumur bisa ditulis macam-macam: `34/10-43 S`, `34/10-43S`, bahkan `0034/10-043S` (pakai nol di depan) di laporan asli. Fungsi `wellbore_pattern()` membuat pola pencarian yang menerima semua variasi itu, tapi tidak salah menangkap `1/2-21` sebagai `1/2-2`.
3. **Apa jenis dokumen ini menurut isinya?** Pertama dicari **judul di halaman sampul** (frasa yang muncul paling awal menang). Kalau tidak ketemu, dihitung **kata kunci** di 15 halaman pertama (misalnya "porosity", "permeability", "plug" untuk analisis core).
4. **Apakah label dari nama file sama dengan label dari isi?** Kalau beda, perlu diperiksa manusia.

Hasil pada 6 file yang kamu unduh:
- 1 file scan → ditandai perlu OCR.
- Nama sumur ditemukan di kelima file yang berisi teks.
- 4 dari 5 file: label dari nama dan dari isi **sama**.
- 1 file **berbeda**: namanya "GEOLOGICAL_COMPLETION_REPORT", tapi sampulnya bertuliskan "End of Well Report Section A". Ini bukan kesalahan kode, tapi contoh nyata kenapa label perlu dicek dengan isi dokumen.

Pelajaran dari proses membuatnya: versi pertama hanya menghitung kata kunci, dan laporan akhir sumur 34/10-43 S (98 halaman) malah dilabel "drilling report", karena bagian pengeborannya panjang. Setelah ditambah aturan "baca judul sampul dulu", labelnya benar. **Seorang labeller manusia juga melihat judul dulu, baru isi.**

---

## Bagian 7. Tes: `tests/test_labeller.py`

Tes adalah kode kecil yang **memeriksa apakah aturan kita benar**. Contoh:

```python
assert label_hc_outcome("OIL/GAS SHOWS")[0] == "SHOWS_ONLY"
```
"Pastikan kalau isinya `OIL/GAS SHOWS`, labelnya `SHOWS_ONLY` (bukan `OIL_AND_GAS`)." Kalau suatu hari aturannya diubah dan jadi salah, tes ini akan gagal dan memberi tahu kita. File `tests/test_validation.py` menguji aturan validasi pandas dengan tabel kecil buatan sendiri (3 sumur, sebagian sengaja dibuat salah). Jalankan semua tes dengan `python -m pytest` (harus 29 passed). Tes untuk Excel dan PDF memakai file contoh kecil yang dibuat otomatis saat tes, jadi tidak butuh file asli.

---

## Bagian 8. File lain

- `README.md`: "etalase" proyek untuk rekruter, dalam bahasa Inggris.
- `PANDUAN_pgAdmin.md`: cara menjalankan proyek di laptop kamu.
- `requirements.txt`: daftar library Python yang dibutuhkan (`psycopg2` dan `SQLAlchemy` untuk menyambung ke PostgreSQL, `pandas` untuk mengolah tabel, `openpyxl` untuk membaca Excel, `pdfplumber` untuk membaca PDF, `matplotlib` untuk grafik, `jupyter` untuk notebook, `pytest` untuk tes).
- `.gitignore`: daftar file yang **tidak** ikut di-upload ke GitHub (file sementara, password).
- `data/`: file CSV asli.
- `output/`: hasil pipeline (ringkasan kualitas data dan review queue), bisa dibuka di Excel.

---

## Cek pemahaman (coba jawab sendiri)

1. Kenapa data mentah disimpan di rak `raw` dan tidak langsung dibersihkan?
2. Apa bedanya `NULL` dan `0`? Kenapa kedalaman air 0 m diubah jadi NULL?
3. Apa yang terjadi kalau Python mencoba menempel label yang tidak ada di taksonomi?
4. Kenapa setiap label menyimpan `rule_id`?
5. Kenapa 63 sumur dimasukkan ke review queue dan tidak langsung diberi label paksa?
6. Apa pembagian tugas antara SQL dan pandas di proyek ini?
7. Kenapa urutan aturan labelling dokumen penting? Beri satu contoh.
8. Bagaimana kode tahu sebuah PDF adalah hasil scan?

Kalau bisa menjawab 8 pertanyaan ini dengan kata-katamu sendiri, kamu sudah siap menjelaskan proyek ini saat wawancara.
