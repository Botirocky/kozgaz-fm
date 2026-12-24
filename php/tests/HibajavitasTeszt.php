<?php

declare(strict_types=1);

use KozgazFM\Beallitasok;
use KozgazFM\Esemeny;
use KozgazFM\Hatter;
use KozgazFM\Szam;
use KozgazFM\Utvonalak;
use KozgazFM\Vezerlo;

function rejtett(object $o, string $nev, mixed ...$ertek): mixed
{
    $p = new ReflectionProperty($o, $nev);
    if ($ertek) {
        $p->setValue($o, $ertek[0]);
    }
    return $p->getValue($o);
}

function hivas(object $o, string $nev, mixed ...$adat): mixed
{
    return (new ReflectionMethod($o, $nev))->invoke($o, ...$adat);
}

function hiba_vezerlo(): Vezerlo
{
    $v = (new ReflectionClass(Vezerlo::class))->newInstanceWithoutConstructor();
    $b = Beallitasok::alapertelmezett();
    $b['ertesites_esemenyek'] = [];
    $v->b = $b;
    $hatter = new Hatter(['alap' => 0, 'letoltes' => 0, 'meres' => 0, 'dalszoveg' => 0]);
    foreach (['hatter' => $hatter, 'csengo' => new KozgazFM\CsengoLejatszo('teszt'), 'proba' => new KozgazFM\CsengoLejatszo('teszt-proba'),
        'zene' => kert_lejatszo(['a', 'b', 'c'], 0), 'bemondo' => new KozgazFM\Bemondo($hatter),
        'tartalek' => new KozgazFM\Tartalek($hatter, fn() => $b), 'stat' => null,
        'ertesito' => new KozgazFM\Ertesito(fn() => $b, $hatter, fn(string $s) => null)] as $nev => $ertek) {
        rejtett($v, $nev, $ertek);
    }
    rejtett($v->zene, 'szol', false);
    return $v;
}

function teszt_betoltes_kozbeni_leallitas_utan_nem_indul_zene(): void
{
    foreach ([Esemeny::ZENE_LEALL, Esemeny::RENDKIVULI, null] as $tipus) {
        $v = hiba_vezerlo();
        rejtett($v, 'autoZene', true);
        rejtett($v->zene, 'inditBetoltesUtan', true);
        rejtett($v, 'riasztas', $tipus === Esemeny::RENDKIVULI);
        if ($tipus === null || $tipus === Esemeny::RENDKIVULI) {
            $v->zeneLeallit();
        } else {
            hivas($v, 'kezel', new Esemeny(new DateTimeImmutable(), $tipus, 1));
        }
        igaz(!rejtett($v->zene, 'inditBetoltesUtan'), 'a függő indítás megmaradt');
    }
}

function teszt_lejatszasi_hiba_nem_torli_a_sajat_fajlt(): void
{
    $z = kert_lejatszo(['a', 'b', 'c'], 0);
    $sajat = Utvonalak::adat() . '/sajat.mp3';
    $letoltott = Utvonalak::mappa('gyorsitotar/youtube') . '/yt2.m4a';
    file_put_contents($sajat, 'x');
    file_put_contents($letoltott, 'x');
    $z->szamok = [new Szam('a', $sajat, 'yt1'), new Szam('b', $letoltott, 'yt2'), new Szam('c', '/x/c.mp3')];
    hivas($z, 'lejatszasiHiba', 'hiba');
    $z->index = 1;
    hivas($z, 'lejatszasiHiba', 'hiba');
    igaz(is_file($sajat), 'a saját fájl törlődött');
    igaz(!is_file($letoltott), 'a hibás letöltés megmaradt');
    unlink($sajat);
}

function teszt_letoltott_szamra_var_ha_kozben_elotte_kikerul_egy(): void
{
    $z = kert_lejatszo([], 0);
    $z->szamok = [new Szam('a', null, 'a'), new Szam('b', null, 'b'), new Szam('c', null, 'c')];
    rejtett($z, 'letoltesAlatt', ['a' => true, 'b' => true, 'c' => true]);
    hivas($z, 'jatszd', 1);
    $b = $z->szamok[1];
    array_shift($z->szamok);
    $z->index = 0;
    igaz(hivas($z, 'varRa', $b), 'a letöltött szám nem indulna el');
    hivas($z, 'jatszd', 1);
    $c = $z->szamok[1];
    $z->index = 0;
    igaz(!hivas($z, 'varRa', $c));
}

function teszt_serult_csengohang_helyett_a_beepitett_jon(): void
{
    $v = hiba_vezerlo();
    $f = ['tipus' => 'hang', 'ertek' => 'sajat:rossz', 'ismetles' => true, 'tartalek' => 'beepitett:riaszto', 'hangero' => null, 'cel' => 'mind'];
    rejtett($v, 'szolo', $f);
    hivas($v, 'csengoHiba');
    egyezik([['ertek' => 'beepitett:riaszto', 'tartalek' => ''] + $f], rejtett($v, 'sor'));
    rejtett($v, 'szolo', rejtett($v, 'sor')[0]);
    rejtett($v, 'sor', []);
    hivas($v, 'csengoHiba');
    egyezik([], rejtett($v, 'sor'));
}

function teszt_kezzel_leallitott_zene_mentestol_nem_indul_ujra(): void
{
    $v = hiba_vezerlo();
    $most = new DateTimeImmutable();
    if ((int)$most->format('G') === 0 || (int)$most->format('G') === 23) {
        throw new TesztKihagyva('éjfél körül nincs zenés szünet');
    }
    $ora = static fn(int $perc): string => $most->modify("{$perc} minutes")->format('H:i');
    $b = $v->b;
    $b['rendek'] = [['nev' => 'Teszt', 'orak' => [['kezdet' => $ora(-50), 'vege' => $ora(-10)], ['kezdet' => $ora(30), 'vege' => $ora(50)]]]];
    $b['kivetelek'] = [$most->format('Y-m-d') => 'Teszt'];
    $b['forrasok'] = [['tipus' => 'mappa', 'nev' => 'Teszt', 'cim' => '/x', 'aktiv' => true]];
    $v->b = $b;
    $v->zeneLeallit();
    hivas($v, 'szinkron');
    igaz(!rejtett($v, 'autoZene'), 'a leállított zene újraindult');
    rejtett($v, 'leallitottSzunet', $most->format('Y-m-d') . '#9');
    $v->zene->forras = null;
    $v->zene->szamok = [];
    hivas($v, 'szinkron');
    igaz(rejtett($v, 'autoZene'), 'másik szünetben indulnia kell');
}

function teszt_bemondas_leallitasa_nem_torli_a_varakozo_csengot(): void
{
    $v = hiba_vezerlo();
    egyezik($v->b['hang_jelzo'], $v->b['hang_gong']);
    rejtett($v, 'sor', [
        ['tipus' => 'hang', 'ertek' => $v->b['hang_jelzo'], 'cel' => 'csengo'],
        ['tipus' => 'hang', 'ertek' => $v->b['hang_gong'], 'cel' => 'bemondas'],
        ['tipus' => 'szoveg', 'ertek' => 'x', 'cel' => 'bemondas'],
        ['tipus' => 'fajl', 'ertek' => 'x', 'cel' => 'bemondas'],
    ]);
    $v->bemondasLeallit();
    egyezik(['csengo'], array_column(rejtett($v, 'sor'), 'cel'));
}

function teszt_ora_visszaallitasakor_nem_csenget_ketszer(): void
{
    $v = hiba_vezerlo();
    $t = new DateTimeImmutable('2026-10-19 08:25:00');
    rejtett($v, 'riasztas', true);
    rejtett($v, 'nap', '2026-10-19');
    rejtett($v, 'reggeliNap', '2026-10-19');
    rejtett($v, 'esemenyek', [new Esemeny($t, Esemeny::BECSENGO, 2)]);
    $elotte = count(array_filter(KozgazFM\Naplo::utolso(2000), static fn($s) => str_contains($s, 'Kihagyva riasztás miatt')));
    foreach ([-1000, 100, -2000, -1700, 100] as $ms) {
        hivas($v, 'utemezo', $t->modify(sprintf('%+d milliseconds', $ms)));
    }
    $utana = count(array_filter(KozgazFM\Naplo::utolso(2000), static fn($s) => str_contains($s, 'Kihagyva riasztás miatt')));
    egyezik(1, $utana - $elotte);
    $nagy = $t->modify('-1 hour');
    hivas($v, 'utemezo', $nagy);
    egyezik($nagy, rejtett($v, 'utolso'));
}
