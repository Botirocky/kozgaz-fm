<?php

declare(strict_types=1);

namespace KozgazFM;

final class Szavazatok
{
    public const NAPI = 5;

    public array $leadott = [];

    public array $napi = [];

    public function __construct(private readonly ?\Closure $ido = null)
    {
    }

    private function ma(): string
    {
        return ($this->ido ? ($this->ido)() : new \DateTimeImmutable())->format('Y-m-d');
    }

    public function mai(string $eszkoz): int
    {
        [$nap, $db] = $this->napi[$eszkoz] ?? ['', 0];
        return $nap === $this->ma() ? $db : 0;
    }

    private function szamol(string $eszkoz, int $valtozas): void
    {
        $ma = $this->ma();
        $this->napi = array_filter($this->napi, static fn(array $n) => $n[0] === $ma);
        $this->napi[$eszkoz] = [$ma, max(0, $this->mai($eszkoz) + $valtozas)];
    }

    public function maradek(string $eszkoz): int
    {
        return max(0, self::NAPI - $this->mai($eszkoz));
    }

    public function szavaztam(string $eszkoz): array
    {
        return array_values(array_map('strval', array_keys(array_filter($this->leadott, static fn(array $e) => isset($e[$eszkoz])))));
    }

    public function valt(string $azon, string $eszkoz, Zenekeres $keresek): bool
    {
        try {
            $k = $keresek->keres($azon);
        } catch (Hiba) {
            return false;
        }
        if ($k['allapot'] !== 'elfogadva' || $k['eszkoz'] === $eszkoz) {
            return false;
        }
        if (isset($this->leadott[$azon][$eszkoz])) {
            if ($this->leadott[$azon][$eszkoz] === $this->ma()) {
                $this->szamol($eszkoz, -1);
            }
            unset($this->leadott[$azon][$eszkoz]);
            return true;
        }
        if ($this->maradek($eszkoz) <= 0) {
            return false;
        }
        $this->leadott[$azon][$eszkoz] = $this->ma();
        $this->szamol($eszkoz, 1);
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
