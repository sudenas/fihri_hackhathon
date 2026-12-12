"""Vatandaşa geri bildirim (SMS). Demo sürümü: gerçek SMS göndermez, giden kutusuna yazar.

Gerçek bir SMS sağlayıcısı bağlanacaksa yalnızca sms_gonder() değişir.
Telefon numarası hiçbir zaman log'a ya da panele açık yazılmaz; yalnızca maskeli hali görünür.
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
    """+905321234567 -> 0532 *** ** 67"""
    if not tel or len(tel) < 13:
        return "***"
    return f"0{tel[3:6]} *** ** {tel[-2:]}"


def sms_gonder(telefon, mesaj):
    """DEMO: mesajı giden kutusuna ekler. Gerçek SMS gönderilmez."""
    kayit = {"zaman": datetime.now(timezone.utc).isoformat(), "alici": maskele(telefon),
             "mesaj": mesaj, "kanal": "sms (demo, gönderilmedi)"}
    with _kilit:
        _giden.append(kayit)
    log.info("SMS (demo) -> %s: %s", kayit["alici"], mesaj)
    return True


def giden_kutusu(son=50):
    with _kilit:
        return list(reversed(_giden[-son:]))
