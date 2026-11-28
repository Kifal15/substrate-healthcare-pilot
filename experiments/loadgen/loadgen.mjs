#!/usr/bin/env node
// E1 load generator: end-to-end latency and throughput of the healthcare chain.
//
// 1. Setup: fund `--senders` accounts and a doctor via sudo, register senders as patients.
// 2. Pre-sign `rate * duration` extrinsics (immortal era, explicit nonces), so signing cost is
//    not part of the measurement.
// 3. Submit them open-loop at a fixed rate, round-robin across `--endpoints`.
// 4. Watch best and finalized heads. A transaction's inclusion time is when the client first
//    sees it in a best block; its finality time is when the canonical block containing it is
//    reported finalized. All times come from one clock on this machine.
// 5. Write txs.csv, blocks.csv and summary.json to `--out`.
//
// Workloads:
//   transfer         balances.transferKeepAlive (baseline, no healthcare logic)
//   appointment      healthcare.scheduleAppointment
//   record-offchain  healthcare.addRecordOffchain (hash + 59-byte locator)
//   record-onchain   healthcare.addRecordOnchain with a `--size`-byte ciphertext

import { ApiPromise, Keyring, WsProvider } from '@polkadot/api';
import { u8aToHex } from '@polkadot/util';
import { blake2AsHex, cryptoWaitReady } from '@polkadot/util-crypto';
import { randomBytes } from 'node:crypto';
import { mkdirSync, writeFileSync } from 'node:fs';
import { performance } from 'node:perf_hooks';
import { parseArgs } from 'node:util';

const { values: opt } = parseArgs({
	options: {
		endpoints: { type: 'string', default: 'ws://127.0.0.1:9944' },
		rate: { type: 'string', default: '10' },
		duration: { type: 'string', default: '60' },
		senders: { type: 'string', default: '200' },
		workload: { type: 'string', default: 'record-offchain' },
		size: { type: 'string', default: '1024' },
		drain: { type: 'string', default: '120' },
		out: { type: 'string', default: './out' },
		label: { type: 'string', default: '' },
	},
});

const ENDPOINTS = opt.endpoints.split(',');
const RATE = Number(opt.rate);
const DURATION = Number(opt.duration);
const SENDERS = Number(opt.senders);
const WORKLOAD = opt.workload;
const SIZE = Number(opt.size);
const DRAIN_S = Number(opt.drain);
const TOTAL = Math.round(RATE * DURATION);
const WORKLOADS = ['transfer', 'appointment', 'record-offchain', 'record-onchain'];
const ZERO_HASH = '0x' + '00'.repeat(32);
const FUND = 10n ** 18n;

if (!WORKLOADS.includes(WORKLOAD)) throw new Error(`unknown workload ${WORKLOAD}`);

const now = () => performance.timeOrigin + performance.now();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const log = (...a) => console.log(new Date().toISOString(), ...a);

async function waitFor(what, check, timeoutS = 180) {
	const end = Date.now() + timeoutS * 1000;
	while (Date.now() < end) {
		if (await check()) return;
		await sleep(1000);
	}
	throw new Error(`timed out waiting for ${what}`);
}

async function onchainNonce(api, address) {
	return (await api.query.system.account(address)).nonce.toNumber();
}

// ---------- setup ----------

async function setup(api, alice, senders, doctor) {
	const start = await onchainNonce(api, alice.address);
	const calls = [...senders, doctor].map((a) =>
		api.tx.sudo.sudo(api.tx.balances.forceSetBalance(a.address, FUND)),
	);
	calls.push(api.tx.sudo.sudo(api.tx.healthcare.assignRole(doctor.address, 'Doctor', ZERO_HASH)));
	let nonce = start;
	for (const c of calls) await c.signAndSend(alice, { nonce: nonce++ });
	await waitFor('funding', async () => (await onchainNonce(api, alice.address)) >= nonce);

	const profiles = await api.query.healthcare.profiles.multi(senders.map((s) => s.address));
	const todo = senders.filter((_, i) => profiles[i].isNone);
	for (const s of todo) {
		const n = await onchainNonce(api, s.address);
		await api.tx.healthcare.registerPatient(ZERO_HASH).signAndSend(s, { nonce: n });
	}
	await waitFor('patient registration', async () => {
		const p = await api.query.healthcare.profiles.multi(senders.map((s) => s.address));
		return p.every((x) => x.isSome);
	});
}

// ---------- workload ----------

function buildCall(api, k, sender, doctor) {
	const contentHash = blake2AsHex(`loadgen-${k}`, 256);
	switch (WORKLOAD) {
		case 'transfer':
			return api.tx.balances.transferKeepAlive(doctor.address, 1);
		case 'appointment':
			return api.tx.healthcare.scheduleAppointment(doctor.address, contentHash, 1_700_000_000 + k);
		case 'record-offchain':
			return api.tx.healthcare.addRecordOffchain(
				sender.address,
				contentHash,
				'ipfs://' + blake2AsHex(`cid-${k}`, 256).slice(2, 54),
			);
		case 'record-onchain':
			// Hex, not a raw Uint8Array: polkadot.js decodes a raw u8a passed as Bytes as if it
			// were already SCALE-encoded (length-prefixed).
			return api.tx.healthcare.addRecordOnchain(sender.address, contentHash, u8aToHex(randomBytes(SIZE)));
	}
}

// Signs entirely offline (no RPC per transaction): immortal era, explicit nonce, genesis hash
// and runtime version taken from the connected API. Yields to the event loop regularly so the
// WebSocket keeps answering the node's pings during long pre-signing runs.
async function presign(api, senders, doctor) {
	const base = await Promise.all(senders.map((s) => onchainNonce(api, s.address)));
	const options = {
		blockHash: api.genesisHash,
		genesisHash: api.genesisHash,
		era: api.registry.createType('ExtrinsicEra', '0x00'),
		runtimeVersion: api.runtimeVersion,
		signedExtensions: api.registry.signedExtensions,
	};
	const txs = new Array(TOTAL);
	for (let k = 0; k < TOTAL; k++) {
		const si = k % SENDERS;
		const nonce = base[si] + Math.floor(k / SENDERS);
		const ext = buildCall(api, k, senders[si], doctor).sign(senders[si], { ...options, nonce });
		txs[k] = {
			k,
			sender: si,
			nonce,
			hex: ext.toHex(),
			hash: ext.hash.toHex(),
			bytes: ext.encodedLength,
			tSubmit: null,
			tAck: null,
			rpcError: null,
			tIncluded: null,
			inclBlock: null,
			tFinalized: null,
			finBlock: null,
			success: null,
		};
		if (k % 500 === 499) await new Promise((r) => setImmediate(r));
	}
	return txs;
}

// ---------- monitor ----------

class Monitor {
	constructor(api, byHash) {
		this.api = api;
		this.byHash = byHash; // tx hash -> tx record
		this.seenAt = new Map(); // block hash -> first time seen as best (or gap-filled)
		this.blocks = []; // finalized block rows
		this.lastFin = null;
		this.queue = Promise.resolve();
		this.errors = 0;
	}

	async start() {
		const h = await this.api.rpc.chain.getFinalizedHead();
		this.lastFin = (await this.api.rpc.chain.getHeader(h)).number.toNumber();
		this.startFin = this.lastFin;
		const maxNormal = this.api.consts.system.blockWeights.perClass.normal.maxTotal.unwrap();
		this.maxNormalRefTime = maxNormal.refTime.toBigInt();
		this.unsubBest = await this.api.rpc.chain.subscribeNewHeads((hd) => this.enqueue(() => this.onBest(hd, now())));
		this.unsubFin = await this.api.rpc.chain.subscribeFinalizedHeads((hd) =>
			this.enqueue(() => this.onFinalized(hd, now())),
		);
	}

	enqueue(fn) {
		this.queue = this.queue.then(fn).catch((e) => {
			this.errors++;
			log('monitor error:', e.message);
		});
	}

	async stop() {
		this.unsubBest?.();
		this.unsubFin?.();
		await this.queue;
	}

	async markIncluded(blockHash, t) {
		const block = await this.api.rpc.chain.getBlock(blockHash);
		for (const ext of block.block.extrinsics) {
			const tx = this.byHash.get(ext.hash.toHex());
			if (tx && tx.tIncluded === null) {
				tx.tIncluded = t;
				tx.inclBlock = blockHash;
			}
		}
	}

	async onBest(header, t) {
		const hash = header.hash.toHex();
		if (this.seenAt.has(hash)) return;
		// Walk back over any blocks we were not notified about (same notification time).
		const chain = [hash];
		let parent = header.parentHash.toHex();
		let n = header.number.toNumber() - 1;
		while (n > this.lastFin && !this.seenAt.has(parent)) {
			chain.push(parent);
			parent = (await this.api.rpc.chain.getHeader(parent)).parentHash.toHex();
			n--;
		}
		for (const h of chain.reverse()) {
			this.seenAt.set(h, t);
			await this.markIncluded(h, t);
		}
	}

	async onFinalized(header, t) {
		const target = header.number.toNumber();
		for (let n = this.lastFin + 1; n <= target; n++) {
			const hash = (await this.api.rpc.chain.getBlockHash(n)).toHex();
			const [signed, apiAt] = await Promise.all([this.api.rpc.chain.getBlock(hash), this.api.at(hash)]);
			const [events, weight, ts] = await Promise.all([
				apiAt.query.system.events(),
				apiAt.query.system.blockWeight(),
				apiAt.query.timestamp.now(),
			]);
			const ok = new Map();
			for (const { phase, event } of events) {
				if (!phase.isApplyExtrinsic) continue;
				const idx = phase.asApplyExtrinsic.toNumber();
				if (this.api.events.system.ExtrinsicSuccess.is(event)) ok.set(idx, true);
				if (this.api.events.system.ExtrinsicFailed.is(event)) ok.set(idx, false);
			}
			let ours = 0;
			let oursOk = 0;
			signed.block.extrinsics.forEach((ext, idx) => {
				const tx = this.byHash.get(ext.hash.toHex());
				if (!tx || tx.tFinalized !== null) return;
				ours++;
				tx.tFinalized = t;
				tx.finBlock = n;
				tx.success = ok.get(idx) ?? null;
				if (tx.success) oursOk++;
				// If the block we first saw it in was not the canonical one, use the canonical
				// block's first-seen time (or finality time if never seen as best).
				if (tx.inclBlock !== hash) {
					tx.tIncluded = this.seenAt.get(hash) ?? t;
					tx.inclBlock = hash;
				}
			});
			const normal = weight.normal.refTime.toBigInt();
			this.blocks.push({
				number: n,
				hash,
				timestampMs: ts.toNumber(),
				tSeenBest: this.seenAt.get(hash) ?? null,
				tFinalized: t,
				extrinsics: signed.block.extrinsics.length,
				ours,
				oursOk,
				sizeBytes: signed.block.encodedLength,
				normalRefTimePs: normal.toString(),
				normalFullness: Number(normal) / Number(this.maxNormalRefTime),
			});
		}
		this.lastFin = Math.max(this.lastFin, target);
	}
}

// ---------- submit ----------

async function submitAll(providers, txs) {
	const t0 = now() + 1000;
	const interval = 1000 / RATE;
	const pending = [];
	let k = 0;
	while (k < txs.length) {
		const t = now();
		while (k < txs.length && t0 + k * interval <= t) {
			const tx = txs[k];
			const p = providers[k % providers.length];
			tx.tSubmit = now();
			pending.push(
				p.send('author_submitExtrinsic', [tx.hex]).then(
					() => (tx.tAck = now()),
					(e) => {
						tx.tAck = now();
						tx.rpcError = String(e.message ?? e).slice(0, 120);
					},
				),
			);
			k++;
		}
		if (k < txs.length) await sleep(Math.max(0, Math.min(5, t0 + k * interval - now())));
	}
	await Promise.all(pending);
}

// ---------- stats ----------

function stats(xs) {
	if (xs.length === 0) return null;
	const s = [...xs].sort((a, b) => a - b);
	const q = (p) => s[Math.min(s.length - 1, Math.floor(p * (s.length - 1)))];
	const mean = s.reduce((a, b) => a + b, 0) / s.length;
	const sd = Math.sqrt(s.reduce((a, b) => a + (b - mean) ** 2, 0) / Math.max(1, s.length - 1));
	return { n: s.length, mean, sd, min: s[0], p50: q(0.5), p95: q(0.95), p99: q(0.99), max: s[s.length - 1] };
}

function summarize(meta, txs, blocks) {
	const accepted = txs.filter((t) => t.rpcError === null);
	const finalized = txs.filter((t) => t.tFinalized !== null);
	const succeeded = finalized.filter((t) => t.success === true);
	const sub = txs.map((t) => t.tSubmit);
	const submitSpanS = (Math.max(...sub) - Math.min(...sub)) / 1000;

	// Throughput over the blocks that carried our transactions, using on-chain timestamps:
	// ours / (timestamp(last) - timestamp(block before first)).
	const withOurs = blocks.filter((b) => b.ours > 0);
	let tps = null;
	if (withOurs.length > 0) {
		const first = blocks.indexOf(withOurs[0]);
		const last = blocks.indexOf(withOurs[withOurs.length - 1]);
		const prevTs = first > 0 ? blocks[first - 1].timestampMs : null;
		const spanS = prevTs !== null ? (blocks[last].timestampMs - prevTs) / 1000 : null;
		const count = blocks.slice(first, last + 1).reduce((a, b) => a + b.oursOk, 0);
		tps = spanS ? { successfulTxs: count, spanS, tps: count / spanS } : null;
		// Steady state: drop the first and last loaded blocks, which only partly overlap the
		// submission window, and divide by the time those interior blocks cover.
		if (tps && last - first >= 3) {
			const inner = blocks.slice(first + 1, last);
			const innerCount = inner.reduce((a, b) => a + b.oursOk, 0);
			const innerSpanS = (blocks[last - 1].timestampMs - blocks[first].timestampMs) / 1000;
			tps.steady = { successfulTxs: innerCount, blocks: inner.length, spanS: innerSpanS, tps: innerCount / innerSpanS };
		}
	}
	const runBlocks = withOurs.length > 0 ? blocks.slice(blocks.indexOf(withOurs[0]), blocks.indexOf(withOurs.at(-1)) + 1) : [];
	const intervals = [];
	for (let i = 1; i < blocks.length; i++) intervals.push((blocks[i].timestampMs - blocks[i - 1].timestampMs) / 1000);
	const errors = {};
	for (const t of txs) if (t.rpcError) errors[t.rpcError] = (errors[t.rpcError] ?? 0) + 1;

	return {
		...meta,
		counts: {
			planned: TOTAL,
			submitted: txs.filter((t) => t.tSubmit !== null).length,
			rpcRejected: txs.length - accepted.length,
			included: txs.filter((t) => t.tIncluded !== null).length,
			finalized: finalized.length,
			dispatchSucceeded: succeeded.length,
			dispatchFailed: finalized.filter((t) => t.success === false).length,
			acceptedNotFinalized: accepted.filter((t) => t.tFinalized === null).length,
		},
		rpcErrors: errors,
		offeredRateTps: RATE,
		achievedSubmitRateTps: txs.length / submitSpanS,
		throughput: tps,
		latencyS: {
			inclusion: stats(succeeded.map((t) => (t.tIncluded - t.tSubmit) / 1000)),
			finality: stats(succeeded.map((t) => (t.tFinalized - t.tSubmit) / 1000)),
			rpcAck: stats(accepted.map((t) => (t.tAck - t.tSubmit) / 1000)),
		},
		blocksDuringLoad: {
			count: runBlocks.length,
			extrinsics: stats(runBlocks.map((b) => b.extrinsics)),
			sizeBytes: stats(runBlocks.map((b) => b.sizeBytes)),
			normalFullness: stats(runBlocks.map((b) => b.normalFullness)),
		},
		blockIntervalS: stats(intervals),
		txBytes: stats(txs.map((t) => t.bytes)),
	};
}

function toCsv(rows, cols) {
	return [cols.join(','), ...rows.map((r) => cols.map((c) => r[c] ?? '').join(','))].join('\n') + '\n';
}

// ---------- main ----------

async function main() {
	await cryptoWaitReady();
	mkdirSync(opt.out, { recursive: true });
	const keyring = new Keyring({ type: 'sr25519' });
	const alice = keyring.addFromUri('//Alice');
	const doctor = keyring.addFromUri('//loadgen//doctor');
	const senders = Array.from({ length: SENDERS }, (_, i) => keyring.addFromUri(`//loadgen//${i}`));

	const api = await ApiPromise.create({ provider: new WsProvider(ENDPOINTS[0]), noInitWarn: true });
	const [chain, nodeVersion, runtime] = await Promise.all([
		api.rpc.system.chain(),
		api.rpc.system.version(),
		api.rpc.state.getRuntimeVersion(),
	]);
	log(`connected to ${chain} (${nodeVersion}), runtime ${runtime.specName} v${runtime.specVersion}`);

	log(`setup: ${SENDERS} senders`);
	await setup(api, alice, senders, doctor);

	log(`pre-signing ${TOTAL} ${WORKLOAD} extrinsics`);
	const txs = await presign(api, senders, doctor);
	log(`pre-signed ${TOTAL} extrinsics`);
	const byHash = new Map(txs.map((t) => [t.hash, t]));

	const providers = ENDPOINTS.map((e) => new WsProvider(e));
	await Promise.all(providers.map((p) => p.isReady));

	const monitor = new Monitor(api, byHash);
	await monitor.start();

	log(`submitting at ${RATE} tx/s for ${DURATION} s across ${ENDPOINTS.length} endpoint(s)`);
	const tStart = now();
	const wallStart = Date.now();
	await submitAll(providers, txs);
	const tSubmitted = now();
	log(`submitted in ${((tSubmitted - tStart) / 1000).toFixed(1)} s; draining up to ${DRAIN_S} s`);

	const accepted = txs.filter((t) => t.rpcError === null);
	const drainEnd = now() + DRAIN_S * 1000;
	while (now() < drainEnd && accepted.some((t) => t.tFinalized === null)) await sleep(1000);
	// Let one more finalized notification land so the last blocks are recorded.
	await sleep(7000);
	await monitor.stop();

	// Timing uses the monotonic clock; blocks are timestamped with the system clock. If the two
	// disagree (e.g. WSL clock drift corrected by stepping), every rate and latency is off by
	// this fraction, so record it for every run.
	const monoElapsed = now() - tStart;
	const wallElapsed = Date.now() - wallStart;
	const clock = {
		monotonicElapsedS: monoElapsed / 1000,
		wallElapsedS: wallElapsed / 1000,
		driftPct: ((wallElapsed - monoElapsed) / monoElapsed) * 100,
	};
	log(`clock drift over run: ${clock.driftPct.toFixed(3)} %`);

	const meta = {
		label: opt.label,
		workload: WORKLOAD,
		recordSizeBytes: WORKLOAD === 'record-onchain' ? SIZE : null,
		durationS: DURATION,
		senders: SENDERS,
		endpoints: ENDPOINTS,
		chain: chain.toString(),
		nodeVersion: nodeVersion.toString(),
		runtime: `${runtime.specName}/${runtime.specVersion}`,
		monitorErrors: monitor.errors,
		clock,
		startedAt: new Date(wallStart).toISOString(),
	};
	const summary = summarize(meta, txs, monitor.blocks);
	writeFileSync(`${opt.out}/summary.json`, JSON.stringify(summary, null, 2));
	writeFileSync(
		`${opt.out}/txs.csv`,
		toCsv(txs, ['k', 'sender', 'nonce', 'hash', 'bytes', 'tSubmit', 'tAck', 'rpcError', 'tIncluded', 'tFinalized', 'finBlock', 'success']),
	);
	writeFileSync(
		`${opt.out}/blocks.csv`,
		toCsv(monitor.blocks, ['number', 'hash', 'timestampMs', 'tSeenBest', 'tFinalized', 'extrinsics', 'ours', 'oursOk', 'sizeBytes', 'normalRefTimePs', 'normalFullness']),
	);
	const c = summary.counts;
	log(
		`done: ${c.dispatchSucceeded}/${c.planned} succeeded, ${c.rpcRejected} rejected, ` +
			`${c.acceptedNotFinalized} not finalized; steady TPS ${summary.throughput?.steady?.tps?.toFixed(1) ?? 'n/a'}; ` +
			`finality p50 ${summary.latencyS.finality?.p50?.toFixed(2) ?? 'n/a'} s`,
	);

	await Promise.all(providers.map((p) => p.disconnect()));
	await api.disconnect();
}

main().catch((e) => {
	console.error(e);
	process.exit(1);
});
