# Cafe POS – Prototipe Assignment 2 (Python 3.10+)

## Cara menjalankan
```
python server.py           # WEB: buka http://127.0.0.1:8000 (Ctrl+C untuk stop)
python server.py --reset   # hapus cafe.db, mulai lagi dari data contoh (bagus sebelum demo)
python server.py --share   # WEB + link publik ngrok untuk teman kelompok (link tercetak di terminal)
python main.py demo        # skenario end-to-end di terminal (OUTPUT 1-7), pakai SQLite sementara (cafe.db tidak berubah)
python main.py             # menu teks (ketik ANGKA pilihan: 1-6, 0 keluar), order tersimpan ke cafe.db
python lexer_demo.py       # token, AST, bytecode (OUTPUT 8-11) untuk Q4(b)
python test_pos.py         # self-check
```
Peta butuh internet (OpenStreetMap). Kalau offline, web otomatis menampilkan input latitude/longitude.
Pembayaran adalah **simulasi** (tidak ada uang/kartu asli).

## Berbagi ke kelompok (`--share`)
1. Sekali saja di laptop yang menjalankan: pasang ngrok, lalu `ngrok config add-authtoken <token>` (token dari dashboard ngrok).
2. Jalankan `python server.py --share`. Link publik tercetak di terminal (domain gratis ngrok tetap sama tiap kali), kirim ke grup.
3. Saat pertama dibuka, ngrok menampilkan halaman peringatan: klik **Visit Site**.
4. Ctrl+C mematikan web **dan** link sekaligus. Setelah uji coba: `python server.py --reset`.

- Jalankan **satu** saja: jangan buka `--share` di dua terminal, atau `ngrok http 8000` terpisah (akun gratis = 1 tunnel).
- Semua yang membuka link memakai `cafe.db` yang sama; laptop harus tetap menyala.
- Tidak ada login: bagikan hanya ke kelompok, pakai data contoh saja.

## Online tanpa laptop: GitHub + Render + Vercel
Pembagian kerja (tetap stdlib Python, tanpa database/library tambahan):
- **GitHub** menyimpan kode. Setiap `git push` otomatis memicu deploy ulang di Render dan Vercel.
- **Render** menjalankan backend `python server.py` (API + SQLite), diatur oleh `render.yaml`.
- **Vercel** menyajikan tampilan (`static/`: halaman + foto menu). Request `/api/...` diteruskan ke Render, diatur oleh `vercel.json`.

Langkah (sekali saja):
1. Push folder ini ke repo GitHub (`cafe.db` dan `__pycache__` tidak ikut, lihat `.gitignore`).
2. Render → **New → Blueprint** → pilih repo → Apply. Catat URL-nya, misal `https://kopi-kita-pos.onrender.com`.
3. Kalau URL Render berbeda, ubah `destination` di `vercel.json` lalu push.
4. Vercel → **Add New → Project** → import repo yang sama → Deploy (pengaturan dibaca dari `vercel.json`).
5. Bagikan link Vercel ke kelompok.

Batas versi gratis (wajar untuk prototipe):
- Render tidur setelah 15 menit tidak dipakai. Buka pertama kali butuh ±1 menit; kalau muncul error, tunggu lalu refresh.
- Data kembali ke data contoh setiap Render restart atau deploy ulang (disk tidak permanen). Order dari uji coba tidak tersimpan lama.
- Tidak ada login: siapa pun yang punya link bisa memakai kasir. Pakai data contoh saja.

## File → Soal
| File | Isi | Soal |
|---|---|---|
| `models.py` | `MenuItem` → `Food`, `Drink`; `Customer`; `Order`; `Payment` → `CashPayment`, `QRPayment`, `EWalletPayment`; `OrderLine` (immutable) | Q1 |
| `db.py` | SQLite (`cafe.db`): satu-satunya metode penyimpanan untuk web, CLI dan demo. 4 tabel, load saat start, simpan tiap transaksi | Q1, Q4(c) |
| `data.py` | data contoh: 12 menu, 5 customer, 8 order (hanya untuk mengisi DB yang masih kosong) | Q1 |
| `functional.py` | laporan penjualan: lambda, map, filter, reduce, rekursi + pattern matching, compose, higher-order `revenue_by`, `haversine_km` (pure); versi imperatif untuk perbandingan | Q2 |
| `rules.py` | rule engine gaya Prolog: fakta, 5 aturan (diskon, free drink, restock, VIP, free delivery), unifikasi, backtracking | Q3 |
| `main.py` | `open_store()` (SQLite) + `price_order()` + `checkout()` = alur end-to-end; CLI; demo termasuk 2 order delivery (free_delivery berhasil & gagal) | Q1–Q4 |
| `server.py` + `static/index.html` | web kasir: ketik nama customer, pilih item, dine-in/takeaway/delivery + peta, bayar cash/QR/e-wallet, struk, laporan, rule engine | Q1–Q4 |
| `class_diagram.md` | diagram kelas (Mermaid) | Q1(a) |
| `lexer_demo.py` | analisis leksikal/sintaks/bytecode dari 1 baris kode asli | Q4(b) |
| `render.yaml`, `vercel.json`, `.gitignore` | konfigurasi deploy online (Render = backend, Vercel = tampilan) | — |
| `static/img/menu/`, `CREDITS.md` | foto menu (Wikimedia Commons, lisensi CC) + sumbernya untuk daftar referensi | — |

## Alur end-to-end (checkout di web)
Nama + item + lokasi (UI) → `Order` (OOP) → `to_record()` → `sales_report()` (functional) → `build_kb()` jadi fakta →
`ask(discount(O,C))`, `ask(free_delivery(O))` (logic) → `apply_discount()`, `set_delivery_fee()` → `pay(Payment)` (OOP, polimorfik) → `save_paid_order()` (SQLite).
