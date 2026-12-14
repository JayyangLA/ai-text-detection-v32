"""Inherited prompts, deterministic I/O and validators. No network transport or detector is imported here."""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
PAIRS = [('D', 'M'), ('R', 'RM'), ('P', 'PM'), ('RP', 'RPM')]
EXPECTED = {'D': (False, False, False), 'R': (False, True, False),
            'M': (False, False, True), 'RM': (False, True, True),
            'P': (True, False, False), 'RP': (True, True, False),
            'PM': (True, False, True), 'RPM': (True, True, True)}


def now():
    return datetime.now(timezone.utc).isoformat()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    raw = value if isinstance(value, bytes) else canonical(value).encode('utf-8')
    return hashlib.sha256(raw).hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8-sig').splitlines() if line.strip()]


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        with temporary.open('w', encoding='utf-8', newline='\n') as handle:
            handle.write(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def append_event(path, value):
    with Path(path).open('a', encoding='utf-8', newline='\n') as handle:
        handle.write(canonical(value) + '\n')
        handle.flush()
        os.fsync(handle.fileno())


def load_protocol(path=SOURCE / 'protocol.json'):
    protocol = read_json(path)
    protocol['baseline_root'] = str(SOURCE.parent)
    flags = {c['condition']: (c['planning'], c['rag'], c['review']) for c in protocol['conditions']}
    if flags != EXPECTED or len(protocol['conditions']) != 8:
        raise ValueError('Protocol must contain exactly the specified eight conditions')
    for role in ['planner', 'writer', 'reviewer', 'revision']:
        if not isinstance(protocol['stage_tokens'][role], int) or protocol['stage_tokens'][role] <= 0:
            raise ValueError('Invalid stage token limit')
    return protocol


def review_tools(protocol):
    path = SOURCE / 'review_tools.py'
    spec = importlib.util.spec_from_file_location('plan_write_original_review_tools', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sanitized_task(task):
    result = {key: task[key] for key in ['task_id', 'split', 'question']}
    if not all(isinstance(v, str) and v.strip() for v in result.values()):
        raise ValueError('Task ID, split and question must be nonempty strings')
    return result


def sanitized_passages(passages):
    result = [{k: p[k] for k in ['id', 'title', 'text']} for p in passages]
    if any(not all(isinstance(v, str) for v in p.values()) or not p['id'] for p in result):
        raise ValueError('Invalid reference passage')
    if len({p['id'] for p in result}) != len(result):
        raise ValueError('Duplicate passage ID')
    return result


def reference_block(passages):
    return '\n\n'.join(f'<passage id="{p["id"]}">\n{p["title"]}\n{p["text"]}\n</passage>' for p in passages) or '(none)'


def build_messages(protocol, role, question, passages, *, plan=None, draft=None, feedback=None):
    template = protocol['prompts'][role]
    values = {'question': question, 'reference_block': reference_block(passages)}
    if role == 'writer':
        values['plan_block'] = '(none)' if plan is None else plan
    elif role == 'reviewer':
        if draft is None:
            raise ValueError('Reviewer requires the actual draft')
        values.update(actual_draft=draft, program_length_report_json=json.dumps(review_tools(protocol).length_report(draft)))
    elif role == 'revision':
        if draft is None or feedback is None:
            raise ValueError('Revision requires draft and validated feedback')
        values.update(actual_draft=draft, validated_feedback_json=feedback)
    elif role != 'planner':
        raise ValueError('Unknown role')
    return [{'role': 'system', 'content': template['system']},
            {'role': 'user', 'content': template['user_template'].format(**values)}]


def build_payload(protocol, role, seed, messages):
    payload = {'model': protocol['model']['id'], 'messages': messages,
               **protocol['sampling'], 'seed': seed, 'max_tokens': protocol['stage_tokens'][role], 'stream': False}
    if role == 'reviewer':
        payload['response_format'] = {'type': 'json_object'}
    return payload


def validate_plan(raw, passages, finish_reason='stop'):
    result = {'parse_status': 'valid', 'errors': [], 'content_word_count': None,
              'within_target_words': None, 'finish_reason': finish_reason,
              'semantic_truth_verified': False, 'forward_raw': True}
    if finish_reason != 'stop':
        result['errors'].append('incomplete_response')

    def unique_object(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError('duplicate_json_key')
            obj[key] = value
        return obj

    try:
        obj = json.loads(raw, object_pairs_hook=unique_object,
                         parse_constant=lambda value: (_ for _ in ()).throw(ValueError('nonfinite_json')))
    except (ValueError, TypeError):
        result['errors'].append('invalid_json')
        result['parse_status'] = 'invalid'
        return result
    if not isinstance(obj, dict) or set(obj) != {'target', 'requested_attribute', 'answer_points', 'unresolved'}:
        result['errors'].append('invalid_top_level_schema')
    else:
        good = isinstance(obj['target'], str) and isinstance(obj['requested_attribute'], str)
        good = good and isinstance(obj['unresolved'], list) and all(isinstance(s, str) for s in obj['unresolved'])
        good = good and isinstance(obj['answer_points'], list)
        if good:
            good = all(isinstance(p, dict) and set(p) == {'point', 'source'} and isinstance(p['point'], str)
                       and isinstance(p['source'], list) and all(isinstance(s, str) for s in p['source'])
                       for p in obj['answer_points'])
        if not good:
            result['errors'].append('invalid_field_types')
        else:
            allowed = {p['id'] for p in passages} | {'model_knowledge', 'unresolved'}
            if any(source not in allowed for p in obj['answer_points'] for source in p['source']):
                result['errors'].append('unknown_source_id')
            words = len(' '.join([obj['target'], obj['requested_attribute']] +
                                [p['point'] for p in obj['answer_points']] + obj['unresolved']).split())
            result.update(content_word_count=words, within_target_words=60 <= words <= 90)
    result['parse_status'] = 'valid' if not result['errors'] else 'invalid'
    return result


class TransportFailure(Exception):
    """Only sanitized error codes are written to disk; never exception text."""

    def __init__(self, code, *, retryable=False, fatal=False, http_status=None, billing_uncertain=False):
        super().__init__(code)
        self.code = code
        self.retryable = retryable
        self.fatal = fatal
        self.http_status = http_status
        self.billing_uncertain = billing_uncertain
