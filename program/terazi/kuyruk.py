"""İş kuyruğu: Queue arayüzü + SqliteQueue.

Kullanıcı istekleri yüksek öncelikle (küçük sayı) öne geçer. Model gerektiren
işler (Aşama 2) model kapalıyken kuyrukta bekler.
"""
import json
from abc import ABC, abstractmethod

from . import ulid
from .store import Store, simdi

ONCELIK_KULLANICI = 10
ONCELIK_GUNLUK = 30
ONCELIK_NORMAL = 50
ONCELIK_ARKA = 80


class Queue(ABC):
    @abstractmethod
    def ekle(self, tur: str, yuk: dict | None = None, oncelik: int = ONCELIK_NORMAL,
             baslik: str = "", model_gerekli: bool = False, tekil: str | None = None) -> str: ...

    @abstractmethod
    def al(self, model_acik: bool, sadece_model: bool = False) -> dict | None: ...

    @abstractmethod
    def geri_birak(self, is_id: str, mesaj: str = "") -> None: ...

    @abstractmethod
    def kullanici_model_isi_var(self) -> bool: ...

    @abstractmethod
    def bitir(self, is_id: str, mesaj: str = "") -> None: ...

    @abstractmethod
    def hata(self, is_id: str, mesaj: str, tekrar: bool = True) -> None: ...

    @abstractmethod
    def ilerleme(self, is_id: str, oran: float, mesaj: str = "") -> None: ...

    @abstractmethod
    def one_al(self, is_id: str) -> None: ...


class SqliteQueue(Queue):
    def __init__(self, store: Store):
        self.s = store
        # Program kapanırken yarım kalan işleri yeniden kuyruğa al
        self.s.calistir("UPDATE is_kuyrugu SET durum='bekliyor', updated_at=? WHERE durum='calisiyor'", (simdi(),))

    def ekle(self, tur, yuk=None, oncelik=ONCELIK_NORMAL, baslik="", model_gerekli=False, tekil=None):
        if tekil:
            var = self.s.tek("SELECT id FROM is_kuyrugu WHERE tekil=? AND durum IN ('bekliyor','calisiyor')", (tekil,))
            if var:
                if oncelik < ONCELIK_NORMAL:
                    self.s.calistir("UPDATE is_kuyrugu SET oncelik=MIN(oncelik, ?), updated_at=? WHERE id=?",
                                    (oncelik, simdi(), var["id"]))
                return var["id"]
        i = ulid.yeni()
        t = simdi()
        self.s.calistir(
            "INSERT INTO is_kuyrugu (id,tur,baslik,yuk,oncelik,durum,model_gerekli,tekil,created_at,updated_at) "
            "VALUES (?,?,?,?,?,'bekliyor',?,?,?,?)",
            (i, tur, baslik or tur, json.dumps(yuk or {}, ensure_ascii=False), oncelik,
             1 if model_gerekli else 0, tekil, t, t))
        return i

    def al(self, model_acik, sadece_model=False):
        """Ana işçi yalnızca algoritma işlerini (model_gerekli=0), AI işçisi yalnızca model işlerini alır."""
        if sadece_model:
            if not model_acik:
                return None
            kosul = "AND model_gerekli=1"
        else:
            kosul = "AND model_gerekli=0"
        r = self.s.tek(f"SELECT * FROM is_kuyrugu WHERE durum='bekliyor' {kosul} "
                       "ORDER BY oncelik ASC, id ASC LIMIT 1")
        if not r:
            return None
        t = simdi()
        n = self.s.calistir("UPDATE is_kuyrugu SET durum='calisiyor', basladi=?, updated_at=?, deneme=deneme+1 "
                            "WHERE id=? AND durum='bekliyor'", (t, t, r["id"]))
        if n == 0:
            return None
        r["yuk"] = json.loads(r["yuk"] or "{}")
        return r

    def bitir(self, is_id, mesaj=""):
        t = simdi()
        self.s.calistir("UPDATE is_kuyrugu SET durum='bitti', ilerleme=1, mesaj=?, bitti=?, updated_at=? WHERE id=?",
                        (mesaj, t, t, is_id))

    def hata(self, is_id, mesaj, tekrar=True):
        t = simdi()
        r = self.s.tek("SELECT deneme FROM is_kuyrugu WHERE id=?", (is_id,))
        if tekrar and r and r["deneme"] < 3:
            self.s.calistir("UPDATE is_kuyrugu SET durum='bekliyor', mesaj=?, updated_at=?, oncelik=oncelik+5 WHERE id=?",
                            (mesaj[:500], t, is_id))
        else:
            self.s.calistir("UPDATE is_kuyrugu SET durum='hata', mesaj=?, bitti=?, updated_at=? WHERE id=?",
                            (mesaj[:500], t, t, is_id))

    def geri_birak(self, is_id, mesaj=""):
        """İşi cezasız kuyruğa geri koy (model kapatıldı ya da kullanıcı isteğine yer açıldı)."""
        self.s.calistir("UPDATE is_kuyrugu SET durum='bekliyor', deneme=MAX(0, deneme-1), mesaj=?, updated_at=? WHERE id=?",
                        (mesaj[:500], simdi(), is_id))

    def kullanici_model_isi_var(self):
        return bool(self.s.tek("SELECT 1 FROM is_kuyrugu WHERE durum='bekliyor' AND model_gerekli=1 AND oncelik<=? LIMIT 1",
                               (ONCELIK_KULLANICI,)))

    def ilerleme(self, is_id, oran, mesaj=""):
        self.s.calistir("UPDATE is_kuyrugu SET ilerleme=?, mesaj=?, updated_at=? WHERE id=?",
                        (max(0.0, min(1.0, oran)), mesaj[:500], simdi(), is_id))

    def one_al(self, is_id):
        self.s.calistir("UPDATE is_kuyrugu SET oncelik=?, updated_at=? WHERE id=? AND durum='bekliyor'",
                        (ONCELIK_KULLANICI, simdi(), is_id))

    def temizle(self, gun: int = 14):
        self.s.calistir("DELETE FROM is_kuyrugu WHERE durum IN ('bitti') "
                        "AND bitti < strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?)",
                        (f"-{gun} days",))
