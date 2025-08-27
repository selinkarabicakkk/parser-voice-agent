from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional, Tuple
from datetime import datetime
import re
import pytz
import phonenumbers
import dateparser
from pydantic import BaseModel
from typing import List, Optional, Tuple


app = FastAPI(title="Clinic Parser API", version="1.1")

# CORS (demo için açık; prod'da kısıtla)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

TR_TZ = pytz.timezone("Europe/Istanbul")

MONTHS_TR = {
    "ocak": 1, "şubat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "haziran": 6,
    "temmuz": 7, "ağustos": 8, "eylül": 9, "ekim": 10, "kasım": 11, "aralık": 12
}

# ---------- OpenAPI modelleri ----------
class TranscriptItem(BaseModel):
    speaker: str
    text: str

class Payload(BaseModel):
    call_id: Optional[str] = None
    transcript: List[TranscriptItem]

# ---------- Yardımcılar ----------
def extract_phone_from_text(t: str) -> Optional[str]:
    """Tek bir cümlede telefon benzeri adayları bul, geçerli olanın E.164 formatını döndür."""
    # + ile başlayan veya sade rakam şeklindeki adayları yakala
    for m in re.findall(r"\+?\d[\d\s\-\(\)]{7,}", t):
        cand = re.sub(r"[^\d+]", "", m)  # boşluk/()- kaldır
        try:
            num = phonenumbers.parse(cand, None if cand.startswith("+") else "TR")
            if phonenumbers.is_valid_number(num):
                return phonenumbers.format_number(num, phonenumbers.PhoneNumberFormat.E164)
        except Exception:
            continue
    return None

def extract_phone(user_texts: List[str]) -> Optional[str]:
    for t in user_texts:
        p = extract_phone_from_text(t)
        if p:
            return p
    return None

def extract_name(user_texts: List[str]) -> Optional[str]:
    patterns = [
        r"\bben\s+([A-ZÇĞİÖŞÜ][a-zçğıöşü]+(?:\s+[A-ZÇĞİÖŞÜ][a-zçğıöşü]+)+)\b",
        r"\bad[ıi]m\s+([A-ZÇĞİÖŞÜ][a-zçğıöşü]+(?:\s+[A-ZÇĞİÖŞÜ][a-zçğıöşü]+)+)\b",
        r"\bismim\s+([A-ZÇĞİÖŞÜ][a-zçğıöşü]+(?:\s+[A-ZÇĞİÖŞÜ][a-zçğıöşü]+)+)\b",
    ]
    for t in user_texts:
        for p in patterns:
            m = re.search(p, t)
            if m:
                return m.group(1).strip()
    # Fallback: iki kelimelik büyük harfli isim
    for t in user_texts:
        m = re.search(r"\b([A-ZÇĞİÖŞÜ][a-zçğıöşü]+ [A-ZÇĞİÖŞÜ][a-zçğıöşü]+)\b", t)
        if m:
            return m.group(1).strip()
    return None

def extract_treatment(user_texts: List[str]) -> Optional[str]:
    blob = " ".join(user_texts).lower()
    blob = blob.replace("â","a").replace("î","i").replace("û","u")
    if "rinoplasti" in blob or "burun" in blob:
        return "Burun Estetiği"
    if "saç" in blob or "ekim" in blob or "greft" in blob:
        return "Saç Ekimi"
    if "diş" in blob or "implant" in blob or "ortodonti" in blob or "porselen" in blob:
        return "Diş Tedavisi"
    return None

def parse_time_from_text(t: str) -> Optional[str]:
    m = re.search(r"saat\s*(\d{1,2})[:\.](\d{2})", t.lower())
    if m:
        hh = int(m.group(1)); mm = int(m.group(2))
        return f"{hh:02d}:{mm:02d}"
    # 9:30 gibi çıplak saat varsa
    m2 = re.search(r"\b(\d{1,2})[:\.](\d{2})\b", t)
    if m2:
        hh = int(m2.group(1)); mm = int(m2.group(2))
        return f"{hh:02d}:{mm:02d}"
    return None

def parse_date_from_text(t: str) -> Optional[str]:
    now_ist = datetime.now(TR_TZ)
    # Önce dateparser
    dt = dateparser.parse(
        t,
        languages=["tr"],
        settings={
            "PREFER_DATES_FROM": "future",
            "RELATIVE_BASE": now_ist,
            "TIMEZONE": "Europe/Istanbul",
            "RETURN_AS_TIMEZONE_AWARE": True,
        },
    )
    if dt:
        return dt.astimezone(TR_TZ).strftime("%Y-%m-%d")

    # Fallback: "18 Eylül" gibi
    m = re.search(r"(\d{1,2})\s*([A-Za-zçğıöşüÇĞİÖŞÜ]+)", t)
    if m:
        day = int(m.group(1))
        mon_name = m.group(2).lower()
        mon = MONTHS_TR.get(mon_name)
        if mon:
            return f"{datetime.now(TR_TZ).year:04d}-{mon:02d}-{day:02d}"
    return None

def parse_tr_datetime(user_texts: List[str]) -> Tuple[Optional[str], Optional[str]]:
    # Önce tarih/saat içermesi muhtemel cümleleri hedefle
    candidates = []
    for t in user_texts:
        tl = t.lower()
        if "saat" in tl or any(m in tl for m in MONTHS_TR.keys()) or re.search(r"\b\d{1,2}[:\.]\d{2}\b", tl):
            candidates.append(t)
    if not candidates:
        candidates = user_texts  # fallback

    date_part = None
    time_part = None
    # Önce aday cümlelerde ara
    for t in candidates:
        time_part = time_part or parse_time_from_text(t)
        date_part = date_part or parse_date_from_text(t)
        if date_part and time_part:
            break

    # Hâlâ yoksa tüm cümlelerden son bir kez dene
    if not date_part:
        for t in user_texts:
            date_part = parse_date_from_text(t)
            if date_part:
                break
    if not time_part:
        for t in user_texts:
            time_part = parse_time_from_text(t)
            if time_part:
                break

    return date_part, time_part

# ---------- Endpoints ----------
@app.get("/")
def health():
    return {"ok": True, "service": "Clinic Parser API"}

@app.post("/parse")
def parse_ep(payload: Payload):
    user_texts = [x.text for x in payload.transcript if x.speaker == "user"]

    name = extract_name(user_texts)
    phone = extract_phone(user_texts)
    treatment = extract_treatment(user_texts)
    d, t = parse_tr_datetime(user_texts)

    return {
        "Name": name,
        "Phone": phone,
        "Treatment": treatment,
        "SourceCallId": payload.call_id,
        "Preferred Date": d,
        "Preferred Time": t
    }
