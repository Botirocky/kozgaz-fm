CREATE TABLE IF NOT EXISTS keresek (
    azon TEXT PRIMARY KEY,
    szoveg TEXT NOT NULL,
    nev TEXT NOT NULL DEFAULT '',
    eszkoz TEXT NOT NULL,
    ip TEXT NOT NULL,
    ido INTEGER NOT NULL,
    nap TEXT NOT NULL,
    allapot TEXT NOT NULL DEFAULT 'kereses',
    allapot_nev TEXT NOT NULL DEFAULT '',
    cim TEXT NOT NULL DEFAULT '',
    ok TEXT NOT NULL DEFAULT '',
    atadva INTEGER NOT NULL DEFAULT 0,
    hely INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS keresek_eszkoz ON keresek (eszkoz, nap);
CREATE INDEX IF NOT EXISTS keresek_atadva ON keresek (atadva);
CREATE INDEX IF NOT EXISTS keresek_ip ON keresek (ip, ido);
CREATE INDEX IF NOT EXISTS keresek_allapot ON keresek (allapot);
CREATE TABLE IF NOT EXISTS ertekek (kulcs TEXT PRIMARY KEY, ertek TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS keresek_ido ON keresek (ido);
CREATE TABLE IF NOT EXISTS szavazat_esemenyek (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    azon TEXT NOT NULL,
    eszkoz TEXT NOT NULL,
    ido INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS szavazat_esemenyek_eszkoz ON szavazat_esemenyek (eszkoz);
DROP TABLE IF EXISTS szavazatok;
CREATE TABLE IF NOT EXISTS eszkoz_alias (
    kulcs TEXT PRIMARY KEY,
    eszkoz TEXT NOT NULL,
    ido INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS eszkoz_alias_ido ON eszkoz_alias (ido);
CREATE TABLE IF NOT EXISTS szavazat_ip (
    azon TEXT NOT NULL,
    ip TEXT NOT NULL,
    ido INTEGER NOT NULL,
    PRIMARY KEY (azon, ip)
);
CREATE INDEX IF NOT EXISTS szavazat_ip_ido ON szavazat_ip (ido);
CREATE INDEX IF NOT EXISTS szavazat_ip_ip ON szavazat_ip (ip);
