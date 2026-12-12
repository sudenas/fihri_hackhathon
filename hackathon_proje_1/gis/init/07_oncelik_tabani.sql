-- #20: anında bildirim giden sınıflar (elektrik arızası, derin çukur/çökme) en az P2 (Öncelikli).
-- Kural gis/kumeleme.py > oncelik_seviyesi içinde; bu betik eski kümeleri bir kez düzeltir (tekrar çalışması zararsız).
UPDATE kumeler SET oncelik_seviyesi = 'P2'
WHERE oncelik_seviyesi = 'P3' AND sinif IN ('elektrik_arizasi', 'cukur_derin_cokme');
