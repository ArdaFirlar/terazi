"""Bağımlılıksız ULID üreteci (Crockford base32, zamana göre sıralanabilir)."""
import os
import threading
import time

_ALFABE = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_kilit = threading.Lock()
_son_ms = 0
_son_rastgele = 0


def _kodla(sayi: int, uzunluk: int) -> str:
    karakterler = []
    for _ in range(uzunluk):
        karakterler.append(_ALFABE[sayi & 31])
        sayi >>= 5
    return "".join(reversed(karakterler))


def yeni() -> str:
    """Monoton ULID: aynı milisaniyede üretilenler de sıralı kalır."""
    global _son_ms, _son_rastgele
    with _kilit:
        ms = int(time.time() * 1000)
        if ms == _son_ms:
            _son_rastgele = (_son_rastgele + 1) & ((1 << 80) - 1)
        else:
            _son_ms = ms
            _son_rastgele = int.from_bytes(os.urandom(10), "big")
        return _kodla(ms, 10) + _kodla(_son_rastgele, 16)
