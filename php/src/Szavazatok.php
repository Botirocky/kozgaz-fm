<?php

declare(strict_types=1);

namespace KozgazFM;

final class Szavazatok
{
    public array $leadott = [];

    public function szavaztam(string $eszkoz): array
    {
        return array_values(array_map('strval', array_keys(array_filter($this->leadott, static fn(array $e) => isset($e[$eszkoz])))));
    }

    public function szavaz(string $azon, string $eszkoz, Zenekeres $keresek): bool
    {
        try {
            $k = $keresek->keres($azon);
        } catch (Hiba) {
            return false;
        }
        if ($k['allapot'] !== 'elfogadva' || $k['eszkoz'] === $eszkoz || isset($this->leadott[$azon][$eszkoz])) {
            return false;
        }
        $this->leadott[$azon][$eszkoz] = true;
        return true;
    }

    public function szamok(): array
    {
        return array_filter(array_map('count', $this->leadott));
    }

    public function takarit(Zenekeres $keresek): void
    {
        $elfogadott = [];
        foreach ($keresek->lista as $k) {
            if ($k['allapot'] === 'elfogadva') {
                $elfogadott[$k['azon']] = true;
            }
        }
        $this->leadott = array_filter(array_intersect_key($this->leadott, $elfogadott));
    }
}
