<?php

declare(strict_types=1);

function teszt_kovetkezo_lista_a_lista_vegen_jelez(): void
{
    $z = kert_lejatszo(['a', 'b', 'c'], 2);
    $jelzes = 0;
    $z->listaVege = function () use (&$jelzes): void {
        $jelzes++;
    };
    $z->kovetkezoLista = true;
    $jatszd = new ReflectionMethod($z, 'jatszd');
    $jatszd->invoke($z, 3);
    egyezik(1, $jelzes);
    egyezik(2, $z->index);
    igaz((new ReflectionMethod($z, 'listaVegen'))->invoke($z));
    $z->index = 1;
    igaz(!(new ReflectionMethod($z, 'listaVegen'))->invoke($z));
    $z->kovetkezoLista = false;
    $z->index = 2;
    igaz(!(new ReflectionMethod($z, 'listaVegen'))->invoke($z));
}
