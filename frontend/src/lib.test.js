import assert from 'node:assert/strict'
import { test } from 'node:test'

import {
  KIND_LABELS,
  alertsByEvent,
  PHISHING_RULES,
  RULE_LABELS,
  flaggedFields,
  formatConfidence,
  formatSize,
  formatTime,
  metaDetails,
  parseList,
  parseMeta,
  scoreTier,
  sortAlerts,
  windowAround,
} from './lib.js'

test('sortAlerts puts the highest score first, ties by id, without mutating the input', () => {
  const input = [
    { id: 3, score: 55 },
    { id: 1, score: 35 },
    { id: 4, score: 90 },
    { id: 2, score: 55 },
  ]
  assert.deepEqual(sortAlerts(input).map((a) => a.id), [4, 2, 3, 1])
  assert.deepEqual(input.map((a) => a.id), [3, 1, 4, 2])
})

test('scoreTier boundaries', () => {
  assert.deepEqual([100, 80, 79, 50, 49, 0].map(scoreTier), ['high', 'high', 'medium', 'medium', 'low', 'low'])
})

test('parseMeta only accepts a JSON object', () => {
  assert.deepEqual(parseMeta('{"size": 5}'), { size: 5 })
  for (const bad of ['not json', '[1, 2]', '3', 'null', '', undefined]) assert.equal(parseMeta(bad), null)
})

test('formatSize', () => {
  assert.deepEqual([2_400_000, 1_800, 999, NaN].map(formatSize), ['2.4 MB', '2 KB', '999 B', ''])
})

test('formatTime shows UTC and survives garbage', () => {
  const text = formatTime('2026-12-14T17:45:00Z')
  assert.match(text, /14/)
  assert.match(text, /17:45/)
  assert.match(text, /UTC$/)
  assert.equal(formatTime('nope'), 'nope')
})

test('metaDetails picks the useful keys and falls back to the raw string', () => {
  const event = { meta: '{"size": 2400000, "device": "USB-SanDisk-32GB", "extra": 1}' }
  assert.deepEqual(metaDetails(event), [['size', '2.4 MB'], ['device', 'USB-SanDisk-32GB']])
  assert.deepEqual(metaDetails({ meta: 'broken{' }), [['raw', 'broken{']])
  assert.deepEqual(metaDetails({ meta: '' }), [])
})

test('windowAround takes 5 either side and clamps at the edges', () => {
  const events = Array.from({ length: 20 }, (_, i) => ({ id: i + 1 }))
  assert.deepEqual(windowAround(events, 10).map((e) => e.id), [5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15])
  assert.deepEqual(windowAround(events, 2).map((e) => e.id), [1, 2, 3, 4, 5, 6, 7])
  assert.deepEqual(windowAround(events, 20).map((e) => e.id), [15, 16, 17, 18, 19, 20])
  assert.equal(windowAround(events, 999).length, 20)
})

test('formatConfidence never claims 100%', () => {
  assert.deepEqual([0.97, 0.5, 1, 0.9999].map(formatConfidence), ['97%', '50%', '99%+', '99%+'])
})

test('every phishing rule has a label and the received-email kind is labelled', () => {
  assert.equal(PHISHING_RULES.size, 6)
  for (const rule of PHISHING_RULES) assert.ok(RULE_LABELS[rule], rule)
  assert.equal(KIND_LABELS.email_received, 'Email received')
})

test('flaggedFields maps alerts to the email parts they are about', () => {
  const alerts = [{ rule: 'display_name_spoof' }, { rule: 'urgent_request' }, { rule: 'after_hours_access' }]
  assert.deepEqual([...flaggedFields(alerts)].sort(), ['body', 'from'])
  assert.deepEqual([...flaggedFields([{ rule: 'reply_to_mismatch' }, { rule: 'risky_attachment' }, { rule: 'suspicious_link' }])].sort(), ['attachments', 'links', 'replyTo'])
  assert.equal(flaggedFields([]).size, 0)
})

test('parseList only accepts a JSON list', () => {
  assert.deepEqual(parseList('[{"name": "a.pdf"}]'), [{ name: 'a.pdf' }])
  for (const bad of ['{"a": 1}', 'nope', '', undefined, 'null']) assert.deepEqual(parseList(bad), [])
})

test('alertsByEvent groups by event, highest score first, one per rule', () => {
  const alerts = [
    { id: 1, event_id: 7, rule: 'urgent_request', score: 50 },
    { id: 2, event_id: 7, rule: 'lookalike_domain', score: 85 },
    { id: 3, event_id: 7, rule: 'urgent_request', score: 50 },
    { id: 4, event_id: 9, rule: 'after_hours_access', score: 55 },
  ]
  const byEvent = alertsByEvent(alerts)
  assert.deepEqual(byEvent.get(7).map((a) => a.rule), ['lookalike_domain', 'urgent_request'])
  assert.deepEqual(byEvent.get(9).map((a) => a.id), [4])
  assert.equal(byEvent.get(8), undefined)
  assert.equal(alertsByEvent([]).size, 0)
})
