"""Vatandaşa geri bildirim (SMS ya da e-posta). Demo sürümü: gerçekten göndermez, giden kutusuna yazar.

Gerçek bir SMS sağlayıcısı / e-posta sunucusu bağlanacaksa yalnızca sms_gonder() / eposta_gonder() değişir.
Telefon numarası ve e-posta hiçbir zaman log'a ya da panele açık yazılmaz; yalnızca maskeli hali görünür.
"""
import logging
import re
import threading
from datetime import datetime, timezone

log = logging.getLogger("bildirim")
_giden = []
_kilit = threading.Lock()


def telefon_duzelt(ham):
    """Türkiye cep numarasını +905XXXXXXXXX biçimine çevirir; geçersizse None."""
    r = re.sub(r"\D", "", ham or "")
    if r.startswith("90"):
        r = r[2:]
    if r.startswith("0"):
        r = r[1:]
    return f"+90{r}" if re.fullmatch(r"5\d{9}", r) else None


def maskele(tel):
    """+905321234567 -> +9053*** ** 67"""
    if not tel or len(tel) < 13:
        return "***"
    return f"{tel[:5]}*** ** {tel[-2:]}"


def sms_gonder(telefon, mesaj):
    """DEMO: mesajı giden kutusuna ekler. Gerçek SMS gönderilmez."""
    kayit = {"zaman": datetime.now(timezone.utc).isoformat(), "alici": maskele(telefon),
             "mesaj": mesaj, "kanal": "sms (demo, gönderilmedi)"}
    with _kilit:
        _giden.append(kayit)
    log.info("SMS (demo) -> %s: %s", kayit["alici"], mesaj)
    return True


_EPOSTA = re.compile(r"[^@\s]{1,64}@[^@\s]{1,190}\.[A-Za-z]{2,24}")


def eposta_duzelt(ham):
    """E-postayı küçük harfe çevirip biçimini denetler; geçersizse None."""
    e = (ham or "").strip().lower()
    return e if len(e) <= 254 and _EPOSTA.fullmatch(e) else None


def eposta_maskele(eposta):
    """ayse.yilmaz@ornek.com -> a***@ornek.com"""
    if not eposta or "@" not in eposta:
        return "***"
    ad, alan = eposta.split("@", 1)
    return f"{ad[:1]}***@{alan}"


def eposta_gonder(eposta, konu, mesaj):
    """DEMO: e-postayı giden kutusuna ekler. Gerçek e-posta gönderilmez."""
    kayit = {"zaman": datetime.now(timezone.utc).isoformat(), "alici": eposta_maskele(eposta),
             "konu": konu, "mesaj": mesaj, "kanal": "e-posta (demo, gönderilmedi)"}
    with _kilit:
        _giden.append(kayit)
    log.info("E-posta (demo) -> %s: %s", kayit["alici"], konu)
    return True


def giden_kutusu(son=50):
    with _kilit:
        return list(reversed(_giden[-son:]))
