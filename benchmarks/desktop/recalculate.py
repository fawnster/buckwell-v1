"""Recalculate original draft desktop measurements offline. Python 3.12+, no weights required."""
import csv
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
GPUS = ('5070 Ti', '5080', '5090')


def read(name):
    with (HERE / name).open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream))


def select(data, gpu, mode, suite='short'):
    return [row for row in data if row['gpu'] == gpu and row['mode'] == mode and row.get('suite', suite) == suite]


def measure(rows):
    assert len(rows) == 15
    assert len({(r['round'], r['task']) for r in rows}) == 15
    assert len({r['promptHash'] for r in rows}) == 5
    n = sum(int(r['completion']) for r in rows)
    engine = sum(float(r['engineMs']) for r in rows) / 1000
    elapsed = sum(float(r['wallMs']) for r in rows) / 1000
    passed = sum(r['staticPass'] == 'true' and r['finish'] == 'stop' for r in rows)
    assert passed == sum(r['uncappedPass'] == 'true' for r in rows)
    return n / engine, elapsed, passed


def main():
    if not __debug__:
        raise RuntimeError('Run without -O so validation checks remain enabled.')
    rows = read('requests.csv')
    long = read('long-requests.csv')
    failures = read('failed-requests.csv')
    assert len(rows) == 360 and len({r['promptHash'] for r in rows}) == 5
    assert len(failures) == 4
    assert {r['launch'] for r in failures if r['gpu'] == '5080'} == {f'short-{i}-fast' for i in (1, 2, 3)}
    assert any(r['launch'] == 'long-3-nospec' and r['gpu'] == '5070 Ti' for r in failures)
    assert not select(rows, '5080', 'fast')
    assert len(long) == 159 and all(int(r['cache']) == 0 for r in long)
    assert not any(r['gpu'] == '5070 Ti' and r['mode'] == 'nospec' and r['round'] == '3' for r in long)
    assert len({(r['gpu'], r['mode'], r['round'], r['target']) for r in long}) == len(long)
    for target in ('131072', '262144', '524288'):
        assert len({(r['hash'], r['prompt']) for r in long if r['target'] == target}) == 1
    for gpu in GPUS:
        print(f'RTX {gpu} | decode tok/s, change vs stock, wall time saved, uncapped static checks')
        for suite, modes in [('short', ('stock', 'strict', 'full8', 'balanced', 'fast', 'nospec')),
                             ('control', ('stock', 'strict'))]:
            baseline, elapsed, _ = measure(select(rows, gpu, 'stock', suite))
            for mode in modes:
                if gpu == '5080' and suite == 'short' and mode == 'fast':
                    print('short   fast       3 aborted launches; no rate')
                    continue
                r = select(rows, gpu, mode, suite)
                rate, wall, passed = measure(r)
                print(f'{suite:7} {mode:9} {rate:7.1f} {100*(rate/baseline-1):+6.1f}% '
                      f'{100*(1-wall/elapsed):+6.1f}% {passed:2}/15')
        def latency(mode):
            group = select(long, gpu, mode)
            assert len(group) == 9 and all(r['pass'] == 'true' for r in group)
            return median(float(r['firstSec']) for r in group if int(r['prompt']) == 519690)
        t0, t1 = latency('stock'), latency('full8')
        print(f'519690 input tokens | first text {t0:.3f}s to {t1:.3f}s ({100*(t1/t0-1):+.1f}%)')
    rate, _, passed = measure(select(rows, '5080', 'fast', 'reserve'))
    print(f'5080 Fast at 768 MiB (separate control): {rate:.1f} tok/s, {passed}/15')
    print('Matched retrieval:', sum(r['pass'] == 'true' for r in long), '/', len(long))


if __name__ == '__main__':
    main()
