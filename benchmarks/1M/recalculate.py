"""Offline calculation from retained Buckwell / Basalt request logs. Python >=3.10."""
import hashlib
import json
from fractions import Fraction
from pathlib import Path
import re


def check(condition, message):
    if not condition:
        raise ValueError(message)


def solve(question):
    # The first train reaches the meeting distance after t minutes from 08:00.
    # Together the two distances are the original gap.
    a, b = (int(x) for x in re.findall(r"(\d+) km/h", question))
    d = int(re.search(r"(\d+) km east", question).group(1))
    hours = re.findall(r"(\d+):00", question)
    lag = 60 * (int(hours[1]) - int(hours[0]))
    minutes = Fraction(60 * d + b * lag, a+b)
    return int(minutes * minutes * a / 60)


def rate(rows):
    return 1000 * sum(x['output'] for x in rows) / sum(x['decode_ms'] for x in rows)


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


root = Path(__file__).parent
rows = [json.loads(s) for s in (root / 'requests.jsonl').read_text(encoding='utf-8').splitlines()]
questions = json.loads((root / 'prompts.json').read_text(encoding='utf-8'))
records = {(r['mode'], r['key']): r for r in rows}
check(len(records) == len(rows), "Duplicate record")
for (mode, key), row in records.items():
    check(sha(row['response']) == row['text_hash'], key + " reply hash mismatch")
    check(len(row['response'].split()) == row['word_count'], key + " word count mismatch")
    check(row['prompt'] + row['output'] + row['room'] == row['ctx'], key + " window mismatch")
    check(row['prompt'] == row['cached'] + row['fresh'], key + " fresh count mismatch")
    check(row['output'] <= row['cap'] and row['decode_ms'] > 0, key + " bad output")
    check(round(rate([row]), 2) == row['tps'], key + " rate mismatch")
    if key.startswith('M'):
        check(sha(questions[key]) == row['prompt_hash'], key + " question mismatch")
        gold = solve(questions[key])
        check(gold == row['expected'], key + " answer key mismatch")
        last = row['response'].strip().splitlines()[-1]
        match = re.fullmatch(r'ANSWER:\s*([+-]?\d+)', last)
        check(bool(match) == row['required_format'], key + " format mismatch")
        if match:
            check((int(match[1]) == gold) == row['correct_number'], key + " answer mismatch")
    if mode == 'fast' and ('stock', key) in records:
        ref = records['stock', key]
        for field in ('prompt_hash', 'ctx', 'prompt', 'cap'):
            check(row[field] == ref[field], key + " mismatch in " + field)

for k in sorted({r['key'] for r in rows}):
    print(k, end=' ')
    for mode in ('stock', 'fast'):
        row = records.get((mode, k))
        if row:
            grade = row.get('status', str(row['word_count']) + ' words')
            print(f"{mode} {row['tps']:.2f} tok/s, TTFT {row['ttft']:.3f}s, {row['cached']} cached, {grade}", end='  ')
    print()
for category, keys in (('Writing', ['P0','P1','P2']), ('Math', ['M'+str(i) for i in range(9)])):
    common = [k for k in keys if ('fast', k) in records and ('stock', k) in records]
    if not common:
        continue
    speeds = {}
    for name in ('stock','fast'):
        selected = [records[name, k] for k in common]
        speeds[name] = rate(selected)
        print(f"{name} {category} {len(common)} matched requests, {speeds[name]:.2f} decode tok/s")
        if category == 'Math':
            print("Numeric passes", sum(r['valid'] for r in selected))
            print("Correct and formatted", sum(r['valid'] and r['required_format'] for r in selected))
        else:
            print("Within 500 to 650 words", sum(500 <= r['word_count'] <= 650 for r in selected))
    print(f"Change {100*(speeds['fast']/speeds['stock']-1):+.2f}%")
