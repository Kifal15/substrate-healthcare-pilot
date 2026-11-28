#!/usr/bin/env node
// Client-side cost of the envelope scheme (see ../crypto/envelope.mjs) per record size:
// encrypt + hash, wrap one key, unwrap, verify hash + decrypt. Median of N timed iterations
// after warm-up, single thread.
//
// Usage: node crypto_bench.mjs [--iterations 2000] [--out file.json]

import { cryptoWaitReady } from '@polkadot/util-crypto';
import { randomBytes } from 'node:crypto';
import { writeFileSync } from 'node:fs';
import { performance } from 'node:perf_hooks';
import { parseArgs } from 'node:util';
import {
	decryptRecord,
	encryptRecord,
	generateRecipientKeys,
	unwrapKey,
	verifyContentHash,
	wrapKey,
} from '../crypto/envelope.mjs';

const { values: opt } = parseArgs({
	options: { iterations: { type: 'string', default: '2000' }, out: { type: 'string', default: '' } },
});
const N = Number(opt.iterations);
const SIZES = [1024, 4096, 16384, 65536];

function time(fn) {
	for (let i = 0; i < Math.min(200, N); i++) fn();
	const xs = [];
	for (let i = 0; i < N; i++) {
		const t = performance.now();
		fn();
		xs.push((performance.now() - t) * 1000);
	}
	xs.sort((a, b) => a - b);
	return { medianUs: xs[Math.floor(xs.length / 2)], p95Us: xs[Math.floor(xs.length * 0.95)] };
}

await cryptoWaitReady();
const doctor = generateRecipientKeys();
const results = [];
for (const size of SIZES) {
	const plaintext = randomBytes(size - 28);
	const { recordKey, ciphertext, contentHash } = encryptRecord(plaintext);
	const wrapped = wrapKey(recordKey, doctor.publicKey);
	const row = {
		ciphertextBytes: ciphertext.length,
		encryptAndHash: time(() => encryptRecord(plaintext)),
		wrapKey: time(() => wrapKey(recordKey, doctor.publicKey)),
		unwrapKey: time(() => unwrapKey(wrapped, doctor)),
		verifyAndDecrypt: time(() => {
			if (!verifyContentHash(ciphertext, contentHash)) throw new Error('hash');
			decryptRecord(recordKey, ciphertext);
		}),
	};
	results.push(row);
	console.log(
		`${String(size).padStart(6)} B  encrypt+hash ${row.encryptAndHash.medianUs.toFixed(1)} µs  ` +
			`wrap ${row.wrapKey.medianUs.toFixed(1)} µs  unwrap ${row.unwrapKey.medianUs.toFixed(1)} µs  ` +
			`verify+decrypt ${row.verifyAndDecrypt.medianUs.toFixed(1)} µs`,
	);
}
const report = { node: process.version, iterations: N, results };
if (opt.out) writeFileSync(opt.out, JSON.stringify(report, null, 2));
