# Story Studio — Rancangan Bot Reels untuk 2 Page Luar Negeri

Tanggal: 2026-12-03

## Tujuan dan alasan
Pemilik ingin penghasilan Facebook yang lebih tinggi dengan menyasar penonton luar negeri (AS/UK/CA/AU), karena bayaran per tayangan di sana lebih tinggi. Bot membuat dan memposting Reels cerita fiksi berbahasa Inggris secara otomatis dan gratis ke dua Page:

| Page | Niche | Gaya gambar |
|---|---|---|
| Karma Came Knocking | drama keluarga, pengkhianatan, balas dendam/karma | realistis sinematik |
| Small Kindness, Big Miracle | kisah haru, kebaikan kecil yang dibalas besar | animasi 3D hangat (generik, tidak meniru studio/karakter mana pun) |

## Sasaran
- 3 Reels/hari per Page, total 6, tanpa campur tangan manual.
- Durasi 60–90 detik; 3 detik pertama langsung konflik; subtitle besar; label "Fictional story".
- Biaya Rp0: tanpa kartu kredit.
- Pemilik pemula: setup lewat langkah klik-klik, bukan coding.

## Bukan sasaran
- Tidak mengunggah ulang atau menerjemahkan cerita orang lain (risiko "konten tidak orisinal").
- Tidak membuat konten yang mengaku kisah nyata.
- Tidak menangani balasan komentar atau DM (bisa jadi tahap berikutnya).

## Hal yang dianggap gagal walaupun teknisnya jalan
- Video tidak ditonton karena gambar tidak konsisten (wajah tokoh berganti-ganti) atau suaranya robotik.
- Akun GitHub dibanned lagi karena polanya mencurigakan.
- Cerita berulang-ulang.

## Batasan (dicek 3 Des 2026)
- **Gemini API gratis**: model Flash dan Flash-Lite gratis tanpa billing; model **gambar Gemini/Imagen berbayar**, jadi tidak dipakai. Nama model berubah-ubah, sehingga ID model disimpan sebagai pengaturan.
- **Pollinations**: endpoint lama `image.pollinations.ai` bisa dipakai tanpa kunci, dibatasi 1 permintaan per 15 detik, dan mungkin diberi watermark; mendaftar akun gratis menghilangkan keduanya.
- **edge-tts** dilaporkan sering gagal dari IP pusat data (GitHub Actions), jadi hanya dipakai sebagai cadangan; suara utama memakai TTS Gemini (tingkat gratis).
- **Reels API Facebook**: start → unggah ke rupload.facebook.com → finish; maksimal 30 posting API per 24 jam per Page; butuh izin `pages_manage_posts`, `pages_read_engagement`, `pages_show_list` (`publish_video` tidak diperlukan).
- **GitHub**: satu akun saja. Repo private mendapat 2.000 menit Actions/bulan; perkiraan pemakaian sekitar 6 menit × 6 × 30 = 1.080 menit.

## Pilihan cara (sudah diputuskan)
- **A. GitHub Actions + Cloudflare sebagai jadwal — DIPILIH.** Berjalan 24 jam tanpa laptop. Risikonya: riwayat banned di GitHub.
- B. Laptop pemilik. Tidak ada risiko GitHub, tetapi laptop harus menyala pada jam posting.
- Kode ditulis supaya bisa dipindah ke B tanpa ditulis ulang (Python biasa + ffmpeg).

## Rancangan
Satu repo private `story-studio`. Satu workflow `make-reel.yml`, dipicu `workflow_dispatch` dengan input `page` (karma / kindness) dan `dry_run`.

Alur satu kali jalan:
1. **Cerita** (`story.py`): Gemini membuat JSON berisi judul, kalimat pembuka, deskripsi tetap tiap tokoh, 8–12 adegan (narasi dan prompt gambar), caption, dan hashtag. Ada daftar judul terakhir (`history/<page>.json`, 60 entri) supaya tidak berulang.
2. **Gambar** (`images.py`): Pollinations 1080×1920; deskripsi tokoh disisipkan ke setiap prompt, dengan seed tetap per cerita; gaya diambil dari pengaturan Page; jeda 16 detik antar permintaan dan 3× coba ulang.
3. **Suara** (`voice.py`): TTS Gemini, satu berkas per adegan supaya waktunya diketahui; suara pria Amerika diatur per Page; cadangannya edge-tts.
4. **Video** (`render.py`): ffmpeg dengan efek zoom pelan per adegan, subtitle besar 3–4 kata per tampilan (waktu dibagi proporsional dengan panjang teks per adegan), label "Fictional story" di atas, nama Page kecil sebagai watermark, dan musik latar opsional (tidak diisi dulu).
5. **Posting** (`publish.py`): Reels API start/upload/finish, deskripsi = caption + hashtag + "Fictional story". Pada mode `dry_run` video hanya disimpan sebagai artifact Actions dan tidak diposting.
6. Riwayat di-commit kembali ke repo.

Pengaturan per Page ada di `pages/<page>.json` (niche, gaya, suara, bahasa caption, ID secret).

**Jadwal**: Cloudflare Worker cron memanggil GitHub API `workflow_dispatch` memakai fine-grained token yang hanya untuk repo ini. Jam diselaraskan dengan jam ramai di AS (ET siang–malam = sekitar tengah malam–pagi WIB):
- Karma: 00:30, 06:30, 09:30 WIB
- Kindness: 01:30, 07:30, 20:30 WIB

**Secrets GitHub**: `GEMINI_API_KEY`, `POLLINATIONS_KEY` (opsional), `FB_PAGE_ID_KARMA`, `FB_TOKEN_KARMA`, `FB_PAGE_ID_KINDNESS`, `FB_TOKEN_KINDNESS`.

## Diserahkan ke pembuat
- Isi prompt cerita dan gaya, ukuran huruf subtitle, kecepatan zoom.
- ID model Gemini dan nama suara TTS yang dipilih (cek yang tersedia gratis saat membuat).
- Penanganan galat: kalau satu tahap gagal, workflow gagal dengan pesan jelas dan tidak memposting video setengah jadi.

## Urutan peluncuran
1. Uji `dry_run` untuk kedua Page, lalu pemilik menonton hasilnya.
2. Posting manual 1 video per Page.
3. Aktifkan jadwal Cloudflare, setidaknya sehari setelah akun GitHub dibuat.
