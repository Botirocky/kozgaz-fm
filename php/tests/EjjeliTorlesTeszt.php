<?php

declare(strict_types=1);

use KozgazFM\Vezerlo;
use KozgazFM\Zenekeres;

function teszt_ejjeli_torles_csak_bekapcsolva_uriti_a_regi_kereseket(): void
{
    foreach ([true, false] as $be) {
        $v = (new ReflectionClass(Vezerlo::class))->newInstanceWithoutConstructor();
        $v->b = ['zenekeres_ejjeli_torles' => $be];
        $v->keresek = new Zenekeres(static fn() => new DateTimeImmutable('2026-10-26 10:00'));
        $v->zene = kert_lejatszo(['a'], 0);
        $regi = $v->keresek->uj('régi', '', 'e', 'ip', 3, []);
        $v->ejjeliKertTorles('2026-10-26');
        egyezik('kereses', $v->keresek->keres($regi['azon'])['allapot']);
        $v->ejjeliKertTorles('2026-10-27');
        egyezik($be ? 'elutasitva' : 'kereses', $v->keresek->keres($regi['azon'])['allapot']);
    }
}
