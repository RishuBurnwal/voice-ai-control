import { test } from 'node:test';
import assert from 'node:assert/strict';
import { formatDialInput, validDialNumber } from '../src/lib/phone-number.ts';

test('US keyboard, formatted paste and digits produce the same E.164 destination', () => {
  for (const value of ['4155550123', '14155550123', '+14155550123', '+1 (415) 555-0123']) {
    const result = formatDialInput(value, 'US', true);
    assert.equal(result.display, '+1 (415) 555-0123');
    assert.equal(validDialNumber(result.number), '+14155550123');
  }
});
test('partial US input formats without manufacturing a valid destination', () => {
  assert.equal(formatDialInput('+1415', 'US', true).display, '+1 (415)');
  assert.equal(validDialNumber('+1415'), null);
  assert.equal(formatDialInput('+', 'US', true).number, '+1');
});
test('international-disabled accounts reject foreign numbers without rewriting the recipient', () => {
  assert.equal(formatDialInput('+919525338036', 'US', true), null);
  assert.equal(formatDialInput('+442079460018', 'US', true), null);
});
test('complete country calling codes immediately select country', () => {
  assert.equal(formatDialInput('+91', 'US', false).country, 'IN');
  assert.equal(formatDialInput('+44', 'US', false).country, 'GB');
  assert.equal(formatDialInput('+49', 'US', false).country, 'DE');
});
test('shared +1 countries resolve from national digits only when unrestricted', () => {
  assert.equal(formatDialInput('+14165550123', 'US', false).country, 'CA');
  assert.equal(formatDialInput('+14165550123', 'US', true).country, 'US');
});
test('malformed input is rejected and US national numbers cannot exceed ten digits', () => {
  assert.equal(formatDialInput('+1abc', 'US', true), null);
  assert.equal(formatDialInput('+1+44', 'US', true), null);
  assert.equal(formatDialInput('+141555501239999', 'US', true), null);
});
