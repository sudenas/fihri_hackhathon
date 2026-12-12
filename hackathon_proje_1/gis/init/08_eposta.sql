-- Vatandaş bilgilendirmesi için e-posta kanalı (SMS'in yanında). KVKK: yalnızca bildirim_izni ile
-- saklanır, panelde gösterilmez, bildirim gönderilince ya da 30 gün sonra silinir.
ALTER TABLE ihbarlar ADD COLUMN IF NOT EXISTS eposta TEXT;
