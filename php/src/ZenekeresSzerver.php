<?php

declare(strict_types=1);

namespace KozgazFM;

final class ZenekeresSzerver
{
    public const KOR_MP = 4;
    public const HIBA_KOR_MP = 20;
    public const MAX_UJ = 20;
    public const MAX_SZAVAZAT = 200;

    public string $hiba = '';
    public ?int $utolso = null;
    private array $tavoli = [];
    private array $elkuldott = [];
    private array $kozvetlen = [];
    public Szavazatok $szavazatok;
    private int $nyugta = 0;
    private string $kozzetett = '';
    private bool $fut = false;
    private float $kovetkezo = 1.0;

    public function __construct(private readonly Hatter $hatter, private readonly Vezerlo $v)
    {
        $this->kovetkezo = microtime(true) + 1;
        $this->szavazatok = new Szavazatok();
    }

    public function allapot(): array
    {
        return ['szavazatok' => array_map(static fn(array $e) => array_keys($e), $this->szavazatok->leadott),
            'tavoli' => array_keys($this->tavoli), 'nyugta' => $this->nyugta];
    }

    public function allapotBetolt(array $adat): void
    {
        foreach ((array)($adat['szavazatok'] ?? []) as $azon => $eszkozok) {
            $this->szavazatok->leadott[(string)$azon] = array_fill_keys(array_map('strval', (array)$eszkozok), true);
        }
        $this->tavoli = array_fill_keys(array_map('strval', (array)($adat['tavoli'] ?? [])), true);
        $this->nyugta = (int)($adat['nyugta'] ?? 0);
    }

    public static function szerverCim(string $cim): string
    {
        $cim = rtrim(trim($cim), '/');
        if ($cim === '') {
            return '';
        }
        if (!str_contains($cim, '://')) {
            $cim = "https://{$cim}";
        }
        $r = parse_url($cim);
        if (!is_array($r) || !in_array($r['scheme'] ?? '', ['http', 'https'], true) || empty($r['host'])) {
            throw new Hiba('A szerver címe http:// vagy https:// kezdetű webcím legyen.', 'validation_error', 422);
        }
        return "{$r['scheme']}://{$r['host']}" . (isset($r['port']) ? ":{$r['port']}" : '') . rtrim($r['path'] ?? '', '/');
    }

    public function beallitva(): bool
    {
        return trim($this->v->b['zenekeres_szerver']) !== '' && trim($this->v->b['zenekeres_szerver_kulcs']) !== '';
    }

    public function cim(): string
    {
        try {
            return self::szerverCim($this->v->b['zenekeres_szerver']);
        } catch (Hiba) {
            return '';
        }
    }

    public function oldal(): string
    {
        $cim = $this->cim();
        return $cim !== '' && trim($this->v->b['zenekeres_szerver_kulcs']) !== '' ? "{$cim}/" : '';
    }

    public function ujraindit(): void
    {
        $this->hiba = '';
        $this->utolso = null;
        $this->elkuldott = [];
        $this->kozzetett = '';
        $this->kovetkezo = microtime(true) + 0.2;
    }

    private function beallitasok(): array
    {
        $b = $this->v->b;
        $ma = date('Y-m-d');
        return ['aktiv' => Zenekeres::nyitva($b), 'auto' => $b['zenekeres_auto'], 'cim' => $b['kijelzo_cim'], 'napi' => $b['zenekeres_napi'],
            'max_perc' => $b['zenekeres_max_perc'], 'min_mp' => $b['zenekeres_min_mp'],
            'tiltott_telefonok' => array_column(array_filter($b['tiltott_telefonok'], static fn($t) => $t['ig'] >= $ma), 'kulcs')];
    }

    private function helyek(): array
    {
        $helyek = [];
        foreach ($this->v->zene->kertSor() as $n => [, $szam]) {
            if ($szam->yt !== '' && !isset($helyek[$szam->yt])) {
                $helyek[$szam->yt] = $n + 1;
            }
        }
        return $helyek;
    }

    private function nyilvanos(): array
    {
        $b = $this->v->b;
        $helyek = $this->helyek();
        $szamok = $this->szavazatok->szamok();
        $sor = [];
        foreach ($this->v->keresek->lista as $k) {
            if (isset($this->tavoli[$k['azon']]) && $k['allapot'] === 'elfogadva' && $k['cim'] !== '') {
                $sor[] = ['azon' => $k['azon'], 'cim' => $k['cim'], 'hely' => $helyek[$k['yt']] ?? 0, 'szavazat' => $szamok[$k['azon']] ?? 0];
            }
        }
        usort($sor, static fn($a, $c) => [$a['hely'] === 0, $a['hely']] <=> [$c['hely'] === 0, $c['hely']]);
        $eszkozok = array_fill_keys(array_column($this->v->keresek->mai(), 'eszkoz'), true);
        foreach ($this->szavazatok->leadott as $e) {
            $eszkozok += array_fill_keys(array_map('strval', array_keys($e)), true);
        }
        ksort($eszkozok, SORT_STRING);
        $adat = [];
        foreach (array_keys($eszkozok) as $e) {
            $e = (string)$e;
            $adat[$e] = ['maradek' => $this->v->keresek->maradek($e, (int)$b['zenekeres_napi']), 'szavaztam' => $this->szavazatok->szavaztam($e),
                'tiltva' => $this->v->telefonTiltott($e)];
        }
        return ['aktiv' => Zenekeres::nyitva($b), 'uzemszunet' => $b['zenekeres_uzemszunet'] ?? '', 'auto' => $b['zenekeres_auto'],
            'cim' => $b['kijelzo_cim'], 'eszkozok' => (object)$adat,
            'max_perc' => $b['zenekeres_max_perc'], 'min_mp' => $b['zenekeres_min_mp'], 'napi' => $b['zenekeres_napi'],
            'szuro_dalszoveg' => $b['szuro_dalszoveg'], 'szuro_korhataros' => $b['szuro_korhataros'], 'sor' => array_slice($sor, 0, 30)];
    }

    private function allapotok(): array
    {
        $lista = [];
        $helyek = $this->helyek();
        foreach ($this->v->keresek->lista as $k) {
            if (isset($this->tavoli[$k['azon']])) {
                $adat = Zenekeres::nyilvanos($k) + ['hely' => $k['allapot'] === 'elfogadva' ? ($helyek[$k['yt']] ?? 0) : 0];
                if (($this->elkuldott[$k['azon']] ?? null) !== $adat) {
                    $lista[] = $adat;
                }
            }
        }
        foreach ($this->kozvetlen as $azon => $adat) {
            if (($this->elkuldott[$azon] ?? null) !== $adat) {
                $lista[] = $adat;
            }
        }
        return $lista;
    }

    public function tick(): void
    {
        if ($this->fut || microtime(true) < $this->kovetkezo) {
            return;
        }
        if (!$this->beallitva() || $this->v->tartalek->passziv()) {
            $this->kovetkezo = microtime(true) + self::KOR_MP;
            return;
        }
        $cim = $this->cim();
        if ($cim === '') {
            $this->hibas('A szerver címe hibás.');
            return;
        }
        $allapotok = $this->allapotok();
        $nyilvanos = json_encode($this->nyilvanos(), JSON_UNESCAPED_UNICODE);
        $this->fut = true;
        $this->hatter->futtat('zenekeres_szerver', ['cim' => $cim, 'kulcs' => trim($this->v->b['zenekeres_szerver_kulcs']),
            'adat' => $this->kuldendo($allapotok, $nyilvanos)],
            fn(?array $valasz) => $this->kesz($valasz ?? [], $allapotok, $nyilvanos), fn(string $h) => $this->hibas($h), 'zenekeres', 20);
    }

    private function kuldendo(array $allapotok, string $nyilvanos): array
    {
        $adat = ['beallitasok' => $this->beallitasok(), 'allapotok' => $allapotok, 'verzio' => KFM_VERZIO];
        if ($nyilvanos !== $this->kozzetett) {
            $adat['nyilvanos'] = json_decode($nyilvanos);
        }
        if ($this->nyugta > 0) {
            $adat['szavazat_nyugta'] = $this->nyugta;
        }
        return $adat;
    }

    private function hibas(string $uzenet): void
    {
        $this->fut = false;
        if ($uzenet !== $this->hiba) {
            $this->v->log("Zenekérés-szerver: {$uzenet}");
        }
        $this->hiba = $uzenet;
        $this->kovetkezo = microtime(true) + self::HIBA_KOR_MP;
    }

    private function kesz(array $valasz, array $elkuldott, string $nyilvanos = ''): void
    {
        $this->fut = false;
        if ($this->hiba !== '') {
            $this->v->log('Zenekérés-szerver: a kapcsolat helyreállt');
        }
        $this->hiba = '';
        $this->utolso = time();
        foreach ($elkuldott as $adat) {
            $this->elkuldott[$adat['azon']] = $adat;
        }
        if ($nyilvanos !== '') {
            $this->kozzetett = $nyilvanos;
        }
        foreach (array_slice(is_array($valasz['uj'] ?? null) ? $valasz['uj'] : [], 0, self::MAX_UJ) as $elem) {
            if (is_array($elem)) {
                $this->fogad($elem);
            }
        }
        $this->takarit();
        foreach (array_slice(is_array($valasz['szavazatok_uj'] ?? null) ? $valasz['szavazatok_uj'] : [], 0, self::MAX_SZAVAZAT) as $e) {
            if (is_array($e) && is_int($e['id'] ?? null) && $e['id'] > $this->nyugta) {
                $this->nyugta = $e['id'];
                $this->szavazatok->szavaz((string)($e['azon'] ?? ''), (string)($e['eszkoz'] ?? ''), $this->v->keresek);
            }
        }
        $this->szavazatok->takarit($this->v->keresek);
        $szamok = $this->szavazatok->szamok();
        $pontok = [];
        foreach ($this->v->keresek->lista as $k) {
            if ($k['yt'] !== '' && isset($this->tavoli[$k['azon']])) {
                $pontok[$k['yt']] = $szamok[$k['azon']] ?? 0;
            }
        }
        $this->v->zene->kertRendez($pontok);
        $tobb = $this->allapotok() || json_encode($this->nyilvanos(), JSON_UNESCAPED_UNICODE) !== $this->kozzetett;
        $this->kovetkezo = microtime(true) + ($tobb ? 0.2 : self::KOR_MP);
    }

    private function fogad(array $elem): void
    {
        [$azon, $szoveg, $nev, $eszkoz, $ip] = array_map(static fn($m) => (string)($elem[$m] ?? ''), ['azon', 'szoveg', 'nev', 'eszkoz', 'ip']);
        if ($azon === '' || $eszkoz === '' || isset($this->tavoli[$azon]) || isset($this->kozvetlen[$azon])) {
            return;
        }
        try {
            $this->v->zenekeresUj($szoveg, $nev, $eszkoz, $ip ?: 'szerver', $azon);
            $this->tavoli[$azon] = true;
        } catch (Hiba $e) {
            $this->kozvetlen[$azon] = ['azon' => $azon, 'szoveg' => mb_substr($szoveg, 0, 150), 'cim' => '', 'allapot' => 'elutasitva',
                'allapot_nev' => 'Elutasítva', 'ok' => $e->getMessage(), 'ido' => date('H:i')];
        }
    }

    private function takarit(): void
    {
        $elok = array_fill_keys(array_column($this->v->keresek->lista, 'azon'), true);
        $this->tavoli = array_intersect_key($this->tavoli, $elok);
        if (count($this->kozvetlen) > 200) {
            $this->kozvetlen = array_slice($this->kozvetlen, -100, null, true);
        }
        foreach (array_keys($this->elkuldott) as $azon) {
            if (!isset($this->tavoli[$azon]) && !isset($this->kozvetlen[$azon])) {
                unset($this->elkuldott[$azon]);
            }
        }
    }

    public static function kuld(string $cim, string $kulcs, array $adat): array
    {
        [$kod, $valasz, $hiba] = Http::keres('POST', "{$cim}/api/gep", json_encode($adat, JSON_UNESCAPED_UNICODE),
            ['Content-Type: application/json', 'X-Kozgaz-FM-Kulcs: ' . $kulcs, 'User-Agent: KozgazFM/' . KFM_VERZIO], 10);
        if ($kod === 0) {
            throw new Hiba("A szerver nem érhető el ({$hiba}).");
        }
        if ($kod === 401 || $kod === 403) {
            throw new Hiba('A szerver nem fogadta el a kulcsot.');
        }
        if ($kod >= 400) {
            throw new Hiba("A szerver hibát jelzett ({$kod}).");
        }
        $tartalom = json_decode($valasz ?: '{}', true);
        if (!is_array($tartalom) || !is_array($tartalom['data'] ?? null)) {
            throw new Hiba('A szerver érvénytelen választ küldött.');
        }
        return $tartalom['data'];
    }
}
