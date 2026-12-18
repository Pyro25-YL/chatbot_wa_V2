import re
from typing import Any, Dict, List, Optional

HIGH_AI_KEYWORDS = [
    "nulis semua",
    "tulis semua",
    "full ai",
    "semua pakai ai",
    "semua pake ai",
    "copy paste",
    "copas",
    "langsung salin",
    "kerjain semua",
    "buatkan semua",
    "tanpa edit",
    "100% ai",
    "semuanya ai",
    "tinggal kumpul",
    "generate semua",
]

MEDIUM_AI_KEYWORDS = [
    "parafrase",
    "paraphrase",
    "ringkas",
    "merangkum",
    "bantu nulis",
    "bantu tulis",
    "draft",
    "draf",
    "susun kalimat",
    "terjemah",
    "translate",
    "koreksi",
    "rapikan kalimat",
]

LOW_AI_KEYWORDS = [
    "kerangka",
    "outline",
    "ide",
    "brainstorm",
    "referensi",
    "cari sumber",
    "cek typo",
    "struktur",
]

INDEPENDENT_KEYWORDS = [
    "analisis",
    "nulis sendiri",
    "tulis sendiri",
    "kerjakan sendiri",
    "kerjain sendiri",
    "baca sendiri",
    "verifikasi",
    "cek sumber",
    "riset sendiri",
    "hitung sendiri",
    "coding sendiri",
    "paham sendiri",
    "review sendiri",
    "evaluasi sendiri",
]


def extract_difficulty_scale(text: str) -> Optional[float]:
    low = text.lower()
    patterns = [
        r"skala\s*(?:kesulitan\s*)?[:\-]?\s*(\d+(?:[.,]\d+)?)",
        r"kesulitan\s*[:\-]?\s*(\d+(?:[.,]\d+)?)",
        r"(\d+(?:[.,]\d+)?)\s*/\s*10\b",
        r"(?:^|\n)\s*4[\.\)]\s*[^\d\n]{0,30}?(\d+(?:[.,]\d+)?)\b",
    ]
    for pat in patterns:
        m = re.search(pat, low)
        if m:
            val = float(m.group(1).replace(",", "."))
            if 0.0 <= val <= 10.0:
                return val
    return None


def calculate_ckai_score(text: str) -> Dict[str, Any]:
    """
    Menghitung skor CKAI Index (0.0 - 10.0) dan kategori secara deterministik di Python.
    """
    low = text.lower()
    difficulty = extract_difficulty_scale(text)
    effective_diff = difficulty if difficulty is not None else 5.0

    matched_high: List[str] = [k for k in HIGH_AI_KEYWORDS if k in low]
    matched_med: List[str] = [k for k in MEDIUM_AI_KEYWORDS if k in low]
    matched_low: List[str] = [k for k in LOW_AI_KEYWORDS if k in low]
    matched_indep: List[str] = [k for k in INDEPENDENT_KEYWORDS if k in low]

    # Basis skor dipengaruhi tingkat kesulitan tugas tanpa AI (skala 0-10)
    score = 2.0 + (effective_diff * 0.35)

    # Tambahan bobot ketergantungan AI
    score += min(4.5, len(matched_high) * 2.0)
    score += min(2.2, len(matched_med) * 1.0)
    score += min(0.9, len(matched_low) * 0.3)

    # Pengurang ketergantungan dari porsi kerja mandiri mahasiswa
    score -= min(2.4, len(matched_indep) * 0.6)

    ckai_score = round(max(0.0, min(10.0, score)), 1)

    if ckai_score <= 3.5:
        kategori = "Rendah (Mandiri)"
    elif ckai_score <= 6.5:
        kategori = "Sedang (Kolaboratif)"
    else:
        kategori = "Tinggi (Perlu Pendampingan)"

    return {
        "ckai_score": ckai_score,
        "kategori": kategori,
        "difficulty": difficulty,
        "matched_high": matched_high,
        "matched_medium": matched_med,
        "matched_low": matched_low,
        "matched_independent": matched_indep,
    }


def format_ckai_header(ckai_score: float, kategori: str) -> str:
    return (
        "📊 *HASIL PENILAIAN CKAI*\n"
        f"• Skor CKAI Index: *{ckai_score}/10*\n"
        f"• Kategori: *{kategori}*"
    )
