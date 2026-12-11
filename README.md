# PRIVORA — Private Cloud Storage & Storage Usage Dashboard

**PRIVORA** adalah layanan *private cloud storage* berbasis **Nextcloud** yang dilengkapi dengan modul **Storage Usage Dashboard** (*read-only*) untuk memantau alokasi dan penggunaan kuota penyimpanan logis pengguna secara terpusat melalui **Nextcloud OCS Provisioning API**.

> **Status Proyek:** Baseline Awal

---

## Arsitektur & Komponen Utama

Sistem berjalan di atas **Docker Compose** dalam satu jaringan *bridge* terisolasi (`cloud_net`):

| Layanan / Kontainer | Teknologi | Port Host | Tanggung Jawab |
| :--- | :--- | :--- | :--- |
| `privora-nextcloud` | Nextcloud 33 (Apache) | `8080` | Autentikasi pengguna, manajemen file/folder, *sharing*, manajemen akun, dan pengaturan kuota |
| `privora-db` | MariaDB 11.8 LTS | *Internal only* | Persistensi database internal Nextcloud (tidak diekspos ke host) |
| `privora-dashboard` | Python 3.12, FastAPI, Vanilla JS, Chart.js | `8000` | Antarmuka *monitoring* kuota (*read-only*) bagi administrator dashboard |

### Prinsip Desain & Batasan Sistem
- **Single Source of Truth:** Nextcloud memegang kendali penuh atas data pengguna, file, *sharing*, dan penetapan kuota.
- **Read-Only Monitoring:** Dashboard hanya melakukan permintaan `GET` ke endpoint resmi OCS Provisioning API (`/ocs/v2.php/cloud/users`) dan tidak pernah mengubah data Nextcloud, melakukan *query* langsung ke MariaDB, maupun memindai direktori file secara rekursif.
- **Penggunaan Kuota Nextcloud:** Seluruh metrik dan grafik merepresentasikan kuota logis akun Nextcloud, bukan kapasitas fisik disk server.

---

## Struktur Repositori

```text
privora/
├── .env.example              # Template variabel lingkungan (aman untuk Git)
├── .gitignore                # Aturan pengecualian file lokal & kredensial
├── docker-compose.yml        # Orkestrasi container MariaDB, Nextcloud, dan Dashboard
├── README.md                 # Dokumentasi ringkas proyek
└── dashboard/
    ├── Dockerfile            # Image container FastAPI dashboard
    ├── requirements.txt      # Dependensi Python
    ├── app/
    │   ├── auth.py           # Autentikasi admin dashboard & session cookie HttpOnly
    │   ├── config.py         # Manajemen konfigurasi berbasis pydantic-settings
    │   ├── main.py           # Endpoint API & static file server
    │   ├── ocs_client.py     # Klien async OCS API v2, normalisasi kuota, & agregasi
    │   └── schemas.py        # Skema Pydantic (DTO)
    ├── static/
    │   ├── index.html        # Antarmuka login & dashboard utama
    │   ├── styles.css        # Styling dark navy-violet
    │   └── app.js            # Logika frontend & visualisasi Chart.js
    └── tests/
        └── test_dashboard.py # Unit & integration tests (pytest)
```

---

## Prasyarat

- **Docker Engine** / **Docker Desktop** (dengan dukungan `docker compose`)
- Browser modern (Chrome, Edge, Firefox)

---

## Cara Menjalankan Proyek (Local Setup)

### 1. Salin dan Konfigurasi File `.env`
Buat file `.env` dari template `.env.example`:

```bash
cp .env.example .env
```

Buka `.env` dan sesuaikan password database, akun admin Nextcloud, kredensial admin dashboard, serta `SESSION_SECRET_KEY` (minimal 32 karakter acak).

### 2. Jalankan Seluruh Kontainer
Bangun *image* dashboard dan jalankan seluruh layanan di latar belakang:

```bash
docker compose up -d --build
```

Tunggu sekitar 30–60 detik pada inisialisasi pertama hingga seluruh kontainer berstatus `(healthy)`:

```bash
docker compose ps
```

### 3. Hubungkan OCS API dengan App Password Nextcloud
1. Buka Nextcloud di **`http://localhost:8080`** dan login menggunakan akun `NEXTCLOUD_ADMIN_USER` dari `.env`.
2. Masuk ke menu **Profil (kanan atas) → Settings → Security → Devices & sessions**.
3. Masukkan nama aplikasi (contoh: `privora-dashboard`), klik **Create new app password**, lalu salin token yang muncul.
4. Tempel token tersebut ke variabel `NEXTCLOUD_API_APP_PASSWORD` di dalam file `.env`.
5. Terapkan ulang konfigurasi ke kontainer dashboard:

```bash
docker compose up -d privora-dashboard
```

### 4. Akses Dashboard PRIVORA
Buka **`http://localhost:8000`** di browser dan masuk menggunakan kredensial `DASHBOARD_ADMIN_USER` dan `DASHBOARD_ADMIN_PASSWORD` yang diatur pada file `.env`.

---

## Menjalankan Pengujian Otomatis (`pytest`)

Untuk memverifikasi kalkulasi kuota (*finite*, *unlimited*, *over-quota*), agregasi, autentikasi sesi, serta penanganan galat OCS API:

```bash
docker compose exec privora-dashboard pytest -v
```

---

## Catatan Pengelolaan Data

- Data file Nextcloud dan database MariaDB disimpan pada Docker *named volumes* (`nextcloud_data` dan `db_data`).
- Gunakan `docker compose down` (tanpa flag `-v`) saat menghentikan layanan agar data pengguna tidak terhapus.