# Panduan Setup Story Studio

Bot ini membuat dan memposting Reels cerita ke dua Page:
- **karma**: Karma Came Knocking
- **kindness**: Small Kindness, Big Miracle

Ikuti langkah di bawah secara berurutan. Tidak perlu menulis kode apa pun.

---

## Langkah 1: Upload kode ke GitHub

1. Masuk ke GitHub dengan akun yang baru (jangan buat akun lain).
2. Klik **+** di kanan atas, lalu **New repository**.
   - Repository name: `story-studio`
   - Pilih **Private**
   - Klik **Create repository**
3. Di halaman repo kosong, klik tautan **uploading an existing file**.
4. Ekstrak file ZIP `story-studio`, buka foldernya, **pilih semua isinya** (termasuk folder `.github`), lalu seret ke halaman GitHub.
5. Di bawah, klik **Commit changes**.

> Pastikan folder `.github` ikut terupload. Kalau tidak terlihat di Windows, aktifkan **View > Hidden items**.

## Langkah 2: Ambil kunci Gemini

1. Buka **aistudio.google.com**, klik **Get API key**, lalu **Create API key**.
2. Salin kuncinya. Jangan kirim kunci ini ke siapa pun.

## Langkah 3: Simpan kunci di GitHub (Secrets)

Di repo `story-studio`, buka **Settings > Secrets and variables > Actions > New repository secret**. Buat secret berikut satu per satu (nama harus persis sama):

| Name | Isi |
|---|---|
| `GEMINI_API_KEY` | kunci dari Langkah 2 |
| `FB_PAGE_ID_KARMA` | ID Page Karma Came Knocking |
| `FB_TOKEN_KARMA` | Page Token Karma Came Knocking |
| `FB_PAGE_ID_KINDNESS` | ID Page Small Kindness, Big Miracle |
| `FB_TOKEN_KINDNESS` | Page Token Small Kindness, Big Miracle |
| `CF_ACCOUNT_ID` | Account ID Cloudflare (lihat di bawah) |
| `CF_AI_TOKEN` | API Token Cloudflare dengan izin Workers AI (lihat di bawah) |

**Cara mengambil kunci gambar Cloudflare (gratis):**
1. Masuk ke **dash.cloudflare.com**. Klik **Workers & Pages** di menu kiri. **Account ID** tertera di panel kanan. Salin.
2. Klik ikon profil di kanan atas > **My Profile > API Tokens > Create Token**.
3. Cari template **Workers AI**, klik **Use template**, lalu **Continue to summary > Create Token**. Salin tokennya.

Tanpa dua kunci Cloudflare ini, bot memakai Pollinations gratis yang jauh lebih lambat dan gambarnya kecil.

ID dan Page Token didapat dari Graph API Explorer: `me/accounts?fields=name,id,access_token`.

## Langkah 4: Uji coba tanpa posting

1. Buka tab **Actions** di repo. Kalau ada tombol hijau untuk mengaktifkan workflows, klik.
2. Klik **Make Reel** di kiri, lalu **Run workflow**.
   - page: `karma`
   - dry_run: **dicentang** (artinya hanya tes)
3. Klik **Run workflow**. Tunggu sekitar 5–8 menit.
4. Klik run yang sudah selesai (centang hijau). Di bagian bawah, pada **Artifacts**, unduh `video-karma`, ekstrak, lalu tonton videonya.
5. Ulangi untuk `kindness`.

Kalau ada tanda **X merah**, klik run tersebut, buka langkah **Make the Reel**, lalu cari baris yang diawali **FAILED:**. Kirim screenshot baris itu ke Claude.

## Langkah 5: Posting pertama (manual)

Sama seperti Langkah 4, tapi **hapus centang dry_run**. Video akan langsung muncul di Page. Cek apakah Reels-nya tampil dengan benar.

## Langkah 6: Nyalakan jadwal otomatis (Cloudflare)

Lakukan ini paling cepat sehari setelah akun GitHub dibuat.

**a. Buat token GitHub khusus**
1. Di GitHub, klik foto profil > **Settings > Developer settings > Personal access tokens > Fine-grained tokens > Generate new token**.
2. Token name: `story-studio-alarm`. Expiration: maksimal yang tersedia.
3. Repository access: **Only select repositories** > `story-studio`.
4. Permissions > Repository permissions > **Actions: Read and write**.
5. Klik **Generate token**, lalu salin tokennya.

**b. Buat Worker di Cloudflare**
1. Masuk ke Cloudflare, buka **Workers & Pages > Create > Create Worker**. Beri nama `story-studio-alarm`, lalu klik **Deploy**.
2. Klik **Edit code**, hapus semua isinya, lalu tempel isi file `cloudflare/worker.js`. Klik **Deploy**.
3. Buka **Settings > Variables and Secrets** dan tambahkan:
   - `GH_OWNER` (Text) = username GitHub Anda
   - `GH_REPO` (Text) = `story-studio`
   - `GH_TOKEN` (**Secret**) = token dari langkah a
4. Buka **Settings > Trigger Events > Add > Cron Triggers** dan tambahkan 6 jadwal ini (waktu UTC):

| Cron | Jam WIB | Page |
|---|---|---|
| `30 17 * * *` | 00:30 | karma |
| `30 23 * * *` | 06:30 | karma |
| `30 2 * * *` | 09:30 | karma |
| `30 18 * * *` | 01:30 | kindness |
| `30 0 * * *` | 07:30 | kindness |
| `30 13 * * *` | 20:30 | kindness |

Selesai. Bot akan berjalan sendiri 6 kali sehari. Pantau hasilnya di tab **Actions** GitHub.

---

### Catatan
- Page Token tidak kedaluwarsa, kecuali kata sandi Facebook diganti atau aplikasi Meta dihapus. Kalau itu terjadi, buat token baru dan perbarui secret-nya.
- Jatah GitHub gratis 2.000 menit per bulan. Bot memakai sekitar 1.100 menit.
- Facebook membatasi 30 Reels lewat API per Page per hari. Bot hanya memakai 3.
