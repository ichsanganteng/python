"""Referensi wilayah administratif Indonesia untuk normalisasi lokasi.

Daftar 38 provinsi mengikuti pembentukan provinsi baru di Papua (2022). Daftar kota/kabupaten
tidak lengkap (514 kabupaten/kota), tetapi mencakup kota besar, ibu kota provinsi, dan wilayah
industri yang sering muncul pada lowongan. Lokasi di luar daftar tetap disimpan apa adanya
(city terisi, province None) sehingga sistem tidak membatasi pencarian hanya pada kota besar.
"""
from __future__ import annotations

from src.utils.text import normalize_key

PROVINCES: list[str] = [
    "Aceh", "Sumatera Utara", "Sumatera Barat", "Riau", "Kepulauan Riau", "Jambi", "Sumatera Selatan",
    "Kepulauan Bangka Belitung", "Bengkulu", "Lampung", "DKI Jakarta", "Jawa Barat", "Banten",
    "Jawa Tengah", "DI Yogyakarta", "Jawa Timur", "Bali", "Nusa Tenggara Barat", "Nusa Tenggara Timur",
    "Kalimantan Barat", "Kalimantan Tengah", "Kalimantan Selatan", "Kalimantan Timur", "Kalimantan Utara",
    "Sulawesi Utara", "Gorontalo", "Sulawesi Tengah", "Sulawesi Barat", "Sulawesi Selatan",
    "Sulawesi Tenggara", "Maluku", "Maluku Utara", "Papua", "Papua Barat", "Papua Barat Daya",
    "Papua Tengah", "Papua Pegunungan", "Papua Selatan",
]

# Alias provinsi (termasuk nama Inggris yang dipakai Kalibrr, singkatan, dan variasi ejaan).
PROVINCE_ALIASES: dict[str, str] = {
    "jakarta": "DKI Jakarta", "dki": "DKI Jakarta", "dki jakarta": "DKI Jakarta", "jkt": "DKI Jakarta",
    "jakarta raya": "DKI Jakarta", "daerah khusus ibukota jakarta": "DKI Jakarta",
    "west java": "Jawa Barat", "jabar": "Jawa Barat", "central java": "Jawa Tengah", "jateng": "Jawa Tengah",
    "east java": "Jawa Timur", "jatim": "Jawa Timur", "yogyakarta": "DI Yogyakarta", "jogja": "DI Yogyakarta",
    "jogjakarta": "DI Yogyakarta", "diy": "DI Yogyakarta", "daerah istimewa yogyakarta": "DI Yogyakarta",
    "special region of yogyakarta": "DI Yogyakarta", "north sumatra": "Sumatera Utara", "sumut": "Sumatera Utara",
    "west sumatra": "Sumatera Barat", "sumbar": "Sumatera Barat", "south sumatra": "Sumatera Selatan",
    "sumsel": "Sumatera Selatan", "riau islands": "Kepulauan Riau", "kepri": "Kepulauan Riau",
    "bangka belitung": "Kepulauan Bangka Belitung", "babel": "Kepulauan Bangka Belitung",
    "west kalimantan": "Kalimantan Barat", "kalbar": "Kalimantan Barat", "central kalimantan": "Kalimantan Tengah",
    "kalteng": "Kalimantan Tengah", "south kalimantan": "Kalimantan Selatan", "kalsel": "Kalimantan Selatan",
    "east kalimantan": "Kalimantan Timur", "kaltim": "Kalimantan Timur", "north kalimantan": "Kalimantan Utara",
    "kaltara": "Kalimantan Utara", "north sulawesi": "Sulawesi Utara", "sulut": "Sulawesi Utara",
    "central sulawesi": "Sulawesi Tengah", "sulteng": "Sulawesi Tengah", "south sulawesi": "Sulawesi Selatan",
    "sulsel": "Sulawesi Selatan", "southeast sulawesi": "Sulawesi Tenggara", "sultra": "Sulawesi Tenggara",
    "west sulawesi": "Sulawesi Barat", "sulbar": "Sulawesi Barat", "west nusa tenggara": "Nusa Tenggara Barat",
    "ntb": "Nusa Tenggara Barat", "east nusa tenggara": "Nusa Tenggara Timur", "ntt": "Nusa Tenggara Timur",
    "north maluku": "Maluku Utara", "malut": "Maluku Utara", "west papua": "Papua Barat",
    "southwest papua": "Papua Barat Daya", "central papua": "Papua Tengah", "highland papua": "Papua Pegunungan",
    "south papua": "Papua Selatan", "nanggroe aceh darussalam": "Aceh", "nad": "Aceh",
}

# Kota / kabupaten -> provinsi. Kunci dalam bentuk normalisasi (huruf kecil).
CITY_TO_PROVINCE: dict[str, str] = {
    # DKI Jakarta
    "jakarta": "DKI Jakarta", "jakarta pusat": "DKI Jakarta", "jakarta selatan": "DKI Jakarta",
    "jakarta barat": "DKI Jakarta", "jakarta timur": "DKI Jakarta", "jakarta utara": "DKI Jakarta",
    "kepulauan seribu": "DKI Jakarta",
    # Jawa Barat
    "bandung": "Jawa Barat", "bekasi": "Jawa Barat", "depok": "Jawa Barat", "bogor": "Jawa Barat",
    "cimahi": "Jawa Barat", "cirebon": "Jawa Barat", "sukabumi": "Jawa Barat", "tasikmalaya": "Jawa Barat",
    "banjar": "Jawa Barat", "karawang": "Jawa Barat", "purwakarta": "Jawa Barat", "subang": "Jawa Barat",
    "garut": "Jawa Barat", "cianjur": "Jawa Barat", "sumedang": "Jawa Barat", "indramayu": "Jawa Barat",
    "majalengka": "Jawa Barat", "kuningan": "Jawa Barat", "ciamis": "Jawa Barat", "pangandaran": "Jawa Barat",
    "bandung barat": "Jawa Barat", "cikarang": "Jawa Barat", "cibinong": "Jawa Barat", "cileungsi": "Jawa Barat",
    "soreang": "Jawa Barat",
    # Banten
    "tangerang": "Banten", "tangerang selatan": "Banten", "serang": "Banten", "cilegon": "Banten",
    "lebak": "Banten", "pandeglang": "Banten", "bsd": "Banten", "serpong": "Banten", "cikupa": "Banten",
    # Jawa Tengah
    "semarang": "Jawa Tengah", "surakarta": "Jawa Tengah", "solo": "Jawa Tengah", "salatiga": "Jawa Tengah",
    "magelang": "Jawa Tengah", "pekalongan": "Jawa Tengah", "tegal": "Jawa Tengah", "kudus": "Jawa Tengah",
    "jepara": "Jawa Tengah", "pati": "Jawa Tengah", "purwokerto": "Jawa Tengah", "banyumas": "Jawa Tengah",
    "cilacap": "Jawa Tengah", "kendal": "Jawa Tengah", "demak": "Jawa Tengah", "klaten": "Jawa Tengah",
    "sukoharjo": "Jawa Tengah", "karanganyar": "Jawa Tengah", "sragen": "Jawa Tengah", "boyolali": "Jawa Tengah",
    "wonogiri": "Jawa Tengah", "purbalingga": "Jawa Tengah", "kebumen": "Jawa Tengah", "purworejo": "Jawa Tengah",
    "temanggung": "Jawa Tengah", "wonosobo": "Jawa Tengah", "banjarnegara": "Jawa Tengah", "brebes": "Jawa Tengah",
    "pemalang": "Jawa Tengah", "batang": "Jawa Tengah", "rembang": "Jawa Tengah", "blora": "Jawa Tengah",
    "grobogan": "Jawa Tengah", "ungaran": "Jawa Tengah",
    # DI Yogyakarta
    "yogyakarta": "DI Yogyakarta", "sleman": "DI Yogyakarta", "bantul": "DI Yogyakarta",
    "kulon progo": "DI Yogyakarta", "gunungkidul": "DI Yogyakarta", "gunung kidul": "DI Yogyakarta",
    # Jawa Timur
    "surabaya": "Jawa Timur", "malang": "Jawa Timur", "sidoarjo": "Jawa Timur", "gresik": "Jawa Timur",
    "mojokerto": "Jawa Timur", "pasuruan": "Jawa Timur", "probolinggo": "Jawa Timur", "kediri": "Jawa Timur",
    "blitar": "Jawa Timur", "madiun": "Jawa Timur", "jember": "Jawa Timur", "banyuwangi": "Jawa Timur",
    "lamongan": "Jawa Timur", "tuban": "Jawa Timur", "bojonegoro": "Jawa Timur", "jombang": "Jawa Timur",
    "nganjuk": "Jawa Timur", "tulungagung": "Jawa Timur", "ponorogo": "Jawa Timur", "lumajang": "Jawa Timur",
    "situbondo": "Jawa Timur", "bondowoso": "Jawa Timur", "batu": "Jawa Timur", "bangkalan": "Jawa Timur",
    "sumenep": "Jawa Timur", "pamekasan": "Jawa Timur", "sampang": "Jawa Timur", "ngawi": "Jawa Timur",
    "magetan": "Jawa Timur", "trenggalek": "Jawa Timur", "pacitan": "Jawa Timur",
    # Bali & Nusa Tenggara
    "denpasar": "Bali", "badung": "Bali", "gianyar": "Bali", "tabanan": "Bali", "buleleng": "Bali",
    "singaraja": "Bali", "klungkung": "Bali", "karangasem": "Bali", "bangli": "Bali", "jembrana": "Bali",
    "kuta": "Bali", "ubud": "Bali", "mataram": "Nusa Tenggara Barat", "lombok": "Nusa Tenggara Barat",
    "lombok barat": "Nusa Tenggara Barat", "lombok tengah": "Nusa Tenggara Barat", "lombok timur": "Nusa Tenggara Barat",
    "sumbawa": "Nusa Tenggara Barat", "bima": "Nusa Tenggara Barat", "kupang": "Nusa Tenggara Timur",
    "labuan bajo": "Nusa Tenggara Timur", "ende": "Nusa Tenggara Timur", "maumere": "Nusa Tenggara Timur",
    # Sumatera
    "medan": "Sumatera Utara", "deli serdang": "Sumatera Utara", "binjai": "Sumatera Utara",
    "pematangsiantar": "Sumatera Utara", "pematang siantar": "Sumatera Utara", "asahan": "Sumatera Utara",
    "simalungun": "Sumatera Utara", "tebing tinggi": "Sumatera Utara", "padang sidempuan": "Sumatera Utara",
    "sibolga": "Sumatera Utara", "tanjungbalai": "Sumatera Utara", "banda aceh": "Aceh", "lhokseumawe": "Aceh",
    "langsa": "Aceh", "sabang": "Aceh", "padang": "Sumatera Barat", "bukittinggi": "Sumatera Barat",
    "payakumbuh": "Sumatera Barat", "pekanbaru": "Riau", "dumai": "Riau", "batam": "Kepulauan Riau",
    "tanjung pinang": "Kepulauan Riau", "tanjungpinang": "Kepulauan Riau", "bintan": "Kepulauan Riau",
    "karimun": "Kepulauan Riau", "jambi": "Jambi", "palembang": "Sumatera Selatan", "prabumulih": "Sumatera Selatan",
    "lubuklinggau": "Sumatera Selatan", "pangkal pinang": "Kepulauan Bangka Belitung",
    "pangkalpinang": "Kepulauan Bangka Belitung", "bengkulu": "Bengkulu", "bandar lampung": "Lampung",
    "lampung": "Lampung", "lampung selatan": "Lampung", "lampung tengah": "Lampung", "metro": "Lampung",
    # Kalimantan
    "pontianak": "Kalimantan Barat", "singkawang": "Kalimantan Barat", "palangkaraya": "Kalimantan Tengah",
    "palangka raya": "Kalimantan Tengah", "banjarmasin": "Kalimantan Selatan", "banjarbaru": "Kalimantan Selatan",
    "samarinda": "Kalimantan Timur", "balikpapan": "Kalimantan Timur", "bontang": "Kalimantan Timur",
    "kutai kartanegara": "Kalimantan Timur", "berau": "Kalimantan Timur", "penajam paser utara": "Kalimantan Timur",
    "nusantara": "Kalimantan Timur", "tarakan": "Kalimantan Utara", "tanjung selor": "Kalimantan Utara",
    # Sulawesi
    "makassar": "Sulawesi Selatan", "gowa": "Sulawesi Selatan", "maros": "Sulawesi Selatan", "parepare": "Sulawesi Selatan",
    "palopo": "Sulawesi Selatan", "manado": "Sulawesi Utara", "bitung": "Sulawesi Utara", "tomohon": "Sulawesi Utara",
    "palu": "Sulawesi Tengah", "kendari": "Sulawesi Tenggara", "baubau": "Sulawesi Tenggara", "gorontalo": "Gorontalo",
    "mamuju": "Sulawesi Barat", "morowali": "Sulawesi Tengah",
    # Maluku & Papua
    "ambon": "Maluku", "tual": "Maluku", "ternate": "Maluku Utara", "tidore": "Maluku Utara", "sofifi": "Maluku Utara",
    "jayapura": "Papua", "manokwari": "Papua Barat", "sorong": "Papua Barat Daya", "nabire": "Papua Tengah",
    "timika": "Papua Tengah", "mimika": "Papua Tengah", "wamena": "Papua Pegunungan", "merauke": "Papua Selatan",
}

# Alias/singkatan kota -> nama kota kanonik.
CITY_ALIASES: dict[str, str] = {
    "jaksel": "Jakarta Selatan", "jakbar": "Jakarta Barat", "jaktim": "Jakarta Timur", "jakut": "Jakarta Utara",
    "jakpus": "Jakarta Pusat", "jkt": "Jakarta", "jakarta city": "Jakarta", "south jakarta": "Jakarta Selatan",
    "west jakarta": "Jakarta Barat", "east jakarta": "Jakarta Timur", "north jakarta": "Jakarta Utara",
    "central jakarta": "Jakarta Pusat", "tangsel": "Tangerang Selatan", "south tangerang": "Tangerang Selatan",
    "jogja": "Yogyakarta", "jogjakarta": "Yogyakarta", "yogya": "Yogyakarta", "solo": "Surakarta",
    "kota bandung": "Bandung", "kota surabaya": "Surabaya", "kota semarang": "Semarang", "kota medan": "Medan",
    "kota makassar": "Makassar", "kota bekasi": "Bekasi", "kota depok": "Depok", "kota bogor": "Bogor",
    "kota tangerang": "Tangerang", "kota malang": "Malang", "kota denpasar": "Denpasar", "kota batam": "Batam",
    "kota balikpapan": "Balikpapan", "kota palembang": "Palembang", "kota pekanbaru": "Pekanbaru",
    "kota padang": "Padang", "kota banjarmasin": "Banjarmasin", "kota samarinda": "Samarinda",
    "kota pontianak": "Pontianak", "kota manado": "Manado", "kota yogyakarta": "Yogyakarta",
    "bali": "Denpasar",  # Kalibrr sering menulis region Bali tanpa kota; dipakai hanya bila kota kosong (lihat normalizer)
}

# Wilayah agregat: satu sebutan mencakup beberapa kota.
REGION_GROUPS: dict[str, list[str]] = {
    "jabodetabek": ["Jakarta", "Bogor", "Depok", "Tangerang", "Bekasi"],
    "jabodetabekjur": ["Jakarta", "Bogor", "Depok", "Tangerang", "Bekasi", "Cianjur"],
    "greater jakarta": ["Jakarta", "Bogor", "Depok", "Tangerang", "Bekasi"],
    "bandung raya": ["Bandung", "Cimahi", "Bandung Barat", "Sumedang"],
    "gerbangkertosusila": ["Gresik", "Bangkalan", "Mojokerto", "Surabaya", "Sidoarjo", "Lamongan"],
    "surabaya raya": ["Surabaya", "Sidoarjo", "Gresik"],
    "joglosemar": ["Yogyakarta", "Surakarta", "Semarang"],
}

JAKARTA_CITIES = {"Jakarta", "Jakarta Pusat", "Jakarta Selatan", "Jakarta Barat", "Jakarta Timur", "Jakarta Utara"}

NATIONWIDE_TERMS = {"seluruh indonesia", "indonesia", "nasional", "semua kota", "seluruh wilayah", "di mana saja",
                    "dimana saja", "mana saja", "all indonesia", "nationwide"}

_PROVINCE_KEYS = {normalize_key(p): p for p in PROVINCES}


def canonical_province(text: str | None) -> str | None:
    """Mengembalikan nama provinsi baku dari teks (alias, bahasa Inggris, variasi ejaan)."""
    if not text:
        return None
    key = normalize_key(text)
    key = key.replace("provinsi ", "").replace("province", "").strip()
    # Kalibrr: "West Java (Jawa Barat)" -> ambil isi kurung bila ada
    if "(" in str(text) and ")" in str(text):
        inner = str(text)[str(text).find("(") + 1 : str(text).find(")")]
        inner_key = normalize_key(inner)
        if inner_key in _PROVINCE_KEYS:
            return _PROVINCE_KEYS[inner_key]
        if inner_key in PROVINCE_ALIASES:
            return PROVINCE_ALIASES[inner_key]
        key = normalize_key(str(text)[: str(text).find("(")])
    if key in _PROVINCE_KEYS:
        return _PROVINCE_KEYS[key]
    if key in PROVINCE_ALIASES:
        return PROVINCE_ALIASES[key]
    return None


def canonical_city(text: str | None) -> str | None:
    """Mengembalikan nama kota/kabupaten baku bila dikenal; None bila tidak ada di referensi."""
    if not text:
        return None
    key = normalize_key(text)
    for prefix in ("kota administrasi ", "kota ", "kabupaten ", "kab. ", "kab ", "city of "):
        if key.startswith(prefix):
            key = key[len(prefix):]
    key = key.replace(" regency", "").replace(" city", "").strip()
    if key in CITY_ALIASES:
        return CITY_ALIASES[key]
    if key in CITY_TO_PROVINCE:
        return key.title() if key not in ("dki jakarta",) else "Jakarta"
    return None


def province_of_city(city: str | None) -> str | None:
    if not city:
        return None
    key = normalize_key(city)
    return CITY_TO_PROVINCE.get(key)


def is_nationwide(text: str | None) -> bool:
    return bool(text) and normalize_key(text) in NATIONWIDE_TERMS
