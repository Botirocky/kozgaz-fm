<?php

declare(strict_types=1);

use KozgazFM\Hiba;
use KozgazFM\Szuro;
use KozgazFM\YouTube;
use KozgazFM\Zenekeres;

function teszt_shorts_link_tiltott(): void
{
    try {
        Zenekeres::youtubeCel('https://www.youtube.com/shorts/abcdefghijk');
        igaz(false, 'a shorts link átment');
    } catch (Hiba) {
    }
}

function teszt_video_jelek(): void
{
    igaz(YouTube::nemZene(YouTube::jelekInfobol(['categories' => ['Comedy']])) !== '');
    igaz(YouTube::nemZene(YouTube::jelekInfobol(['categories' => ['Music']])) === '');
    igaz(YouTube::ketes(YouTube::jelekInfobol(['categories' => ['Entertainment']])));
    igaz(YouTube::nemZene(YouTube::jelekInfobol(['categories' => ['Music'], 'width' => 1080, 'height' => 1920])) !== '');
    $info = ['automatic_captions' => ['en' => [['ext' => 'json3', 'url' => 'en']], 'hu-orig' => [['ext' => 'json3', 'url' => 'hu']]]];
    igaz(YouTube::jelekInfobol($info)['felirat_url'] === 'hu');
}

function teszt_youtube_cenzura_eros(): void
{
    $e = Szuro::ertekel(str_repeat("hozd vissza azt a [\u{00A0}__\u{00A0}] fogót ", 3) . str_repeat('a [ __ ] ', 3));
    igaz($e['eros'] === 6 && Szuro::tragar($e));
}

function teszt_nem_zene_elutasitva(): void
{
    $ks = new Zenekeres();
    $k = $ks->uj('valami', '', 'e1', '1.2.3.4', 5, []);
    $k = $ks->talalat($k['azon'], 'abcdefghijk', 'Valami videó', 200, 5, [], nemZene: 'Csak zenét.');
    igaz($k['allapot'] === 'elutasitva' && $k['ok'] === 'Csak zenét.');
}
