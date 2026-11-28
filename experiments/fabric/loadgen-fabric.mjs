#!/usr/bin/env node
// Fabric baseline load generator, with the same method and output schema as loadgen.mjs.
//
// 1. Setup: User1@org1 registers as a patient; Admin@org1 assigns the doctor role to User1@org2.
// 2. `--workers` processes each pre-create and sign their share of the `rate * duration`
//    proposals (transaction k belongs to worker k mod W) before the run.
// 3. All workers submit open-loop on one shared schedule (transaction k is due at t0 + k/rate)
//    through peer0.org1's gateway: endorse, then submit to the orderer, then wait for the commit
//    status. Endorsing and signing the transaction envelope happen at run time because they
//    depend on the endorsement responses. Each Fabric transaction costs the client three gRPC
//    calls, which one Node.js process cannot sustain above ~150 tx/s, hence the worker processes
//    (as in Caliper).
// 4. A transaction's commit time is when its commit status arrives. Fabric (Raft ordering) has
//    no forks, so commit is final: latencyS.inclusion and latencyS.finality are both the commit
//    latency, reported under the same keys as the Substrate runs. Endorse and order phases are
//    reported separately. Block arrival times come from the coordinator's block event stream.
// 5. The coordinator merges the workers' results and writes txs.csv, blocks.csv and
//    summary.json to `--out`.
//
// Workloads: appointment, record-offchain, record-onchain (`--size`-byte ciphertext).

import * as grpc from '@grpc/grpc-js';
import { connect, hash, signers } from '@hyperledger/fabric-gateway';
import { fork } from 'node:child_process';
import { createHash, createPrivateKey, randomBytes } from 'node:crypto';
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { performance } from 'node:perf_hooks';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';

const { values: opt } = parseArgs({
	options: {
		network: { type: 'string', default: `${process.env.HOME}/fabric/fabric-samples/hc-network` },
		rate: { type: 'string', default: '10' },
		duration: { type: 'string', default: '60' },
		workload: { type: 'string', default: 'record-offchain' },
		size: { type: 'string', default: '1024' },
		drain: { type: 'string', default: '120' },
		workers: { type: 'string', default: '8' },
		out: { type: 'string', default: './out' },
		label: { type: 'string', default: '' },
		// Internal: set when this process is a worker.
		'worker-index': { type: 'string' },
	},
});
const RATE = Number(opt.rate);
const DURATION = Number(opt.duration);
const SIZE = Number(opt.size);
const DRAIN_S = Number(opt.drain);
const WORKERS = Number(opt.workers);
const TOTAL = Math.round(RATE * DURATION);
const WORKLOAD = opt.workload;
if (!['appointment', 'record-offchain', 'record-onchain'].includes(WORKLOAD)) throw new Error(`unknown workload ${WORKLOAD}`);
const CHANNEL = 'healthchannel';
const CC = 'healthcare';
const ZERO = '00'.repeat(32);

const now = () => performance.timeOrigin + performance.now();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const log = (...a) => console.log(new Date().toISOString(), ...a);
const utf8 = (b) => Buffer.from(b).toString('utf8');

function identity(org, user, port) {
	const base = `${opt.network}/organizations/peerOrganizations/${org}.example.com`;
	const msp = `${base}/users/${user}@${org}.example.com/msp`;
	const keyDir = `${msp}/keystore`;
	return {
		mspId: org === 'org1' ? 'Org1MSP' : 'Org2MSP',
		cert: readFileSync(`${msp}/signcerts/${readdirSync(`${msp}/signcerts`)[0]}`),
		key: createPrivateKey(readFileSync(`${keyDir}/${readdirSync(keyDir)[0]}`)),
		tlsCert: readFileSync(`${base}/peers/peer0.${org}.example.com/tls/ca.crt`),
		endpoint: `localhost:${port}`,
		hostAlias: `peer0.${org}.example.com`,
	};
}

function gateway(id) {
	const client = new grpc.Client(id.endpoint, grpc.credentials.createSsl(id.tlsCert), {
		'grpc.ssl_target_name_override': id.hostAlias,
		// gRPC's default 4 MiB receive limit is below the matched profile's block size (blocks of
		// ~4 MB, up to AbsoluteMaxBytes = 10 MB), which kills the block event stream.
		'grpc.max_receive_message_length': 64 * 1024 * 1024,
	});
	const gw = connect({
		client,
		identity: { mspId: id.mspId, credentials: id.cert },
		signer: signers.newPrivateKeySigner(id.key),
		hash: hash.sha256,
		evaluateOptions: () => ({ deadline: Date.now() + 30_000 }),
		endorseOptions: () => ({ deadline: Date.now() + 120_000 }),
		submitOptions: () => ({ deadline: Date.now() + 120_000 }),
		commitStatusOptions: () => ({ deadline: Date.now() + 600_000 }),
	});
	const network = gw.getNetwork(CHANNEL);
	return { client, gw, network, contract: network.getContract(CC) };
}

function close(g) {
	g.gw.close();
	g.client.close();
}

async function setup(patientGw, doctorGw, adminGw) {
	const patientId = utf8(await patientGw.contract.evaluateTransaction('MyID'));
	const doctorId = utf8(await doctorGw.contract.evaluateTransaction('MyID'));
	try {
		await patientGw.contract.submitTransaction('RegisterPatient', ZERO);
	} catch (e) {
		if (!String(e.details?.[0]?.message ?? e.message).includes('AlreadyRegistered')) throw e;
	}
	await adminGw.contract.submitTransaction('AssignRole', doctorId, 'Doctor', ZERO);
	return { patientId, doctorId };
}

function args(k, patientId, doctorId) {
	const contentHash = createHash('sha256').update(`loadgen-${k}`).digest('hex');
	switch (WORKLOAD) {
		case 'appointment':
			return ['ScheduleAppointment', doctorId, contentHash, String(1_700_000_000 + k)];
		case 'record-offchain':
			return ['AddRecordOffchain', patientId, contentHash, 'ipfs://' + createHash('sha256').update(`cid-${k}`).digest('hex').slice(0, 52)];
		case 'record-onchain':
			return ['AddRecordOnchain', patientId, contentHash, randomBytes(SIZE).toString('base64')];
	}
}

// ---------- worker ----------

// Runs in each worker process: pre-sign this worker's share, then submit it on the shared
// schedule when the coordinator sends t0, and send back the per-transaction records.
async function worker(index) {
	const g = gateway(identity('org1', 'User1', 7051));
	const ask = (type) => new Promise((resolve) => process.once('message', (m) => m.type === type && resolve(m)));
	const { patientId, doctorId } = await ask('init');

	const txs = [];
	for (let k = index; k < TOTAL; k += WORKERS) {
		const [name, ...a] = args(k, patientId, doctorId);
		const proposal = g.contract.newProposal(name, { arguments: a });
		txs.push({
			k,
			proposal,
			txId: proposal.getTransactionId(),
			bytes: proposal.getBytes().length,
			tSubmit: null,
			tEndorsed: null,
			tOrdered: null,
			tCommitted: null,
			rpcError: null,
			block: null,
			code: null,
			success: null,
		});
		if (txs.length % 500 === 0) await new Promise((r) => setImmediate(r));
	}
	process.send({ type: 'ready', count: txs.length });

	const { t0 } = await ask('start');
	const interval = 1000 / RATE;
	const pending = [];
	let i = 0;
	while (i < txs.length) {
		const t = now();
		while (i < txs.length && t0 + txs[i].k * interval <= t) {
			const tx = txs[i++];
			tx.tSubmit = now();
			pending.push(
				(async () => {
					try {
						const endorsed = await tx.proposal.endorse();
						tx.tEndorsed = now();
						const commit = await endorsed.submit();
						tx.tOrdered = now();
						const status = await commit.getStatus();
						tx.tCommitted = now();
						tx.block = Number(status.blockNumber);
						tx.code = status.code;
						tx.success = status.successful;
					} catch (e) {
						tx.rpcError = String(e.details?.[0]?.message ?? e.message ?? e).slice(0, 120);
					} finally {
						tx.proposal = null;
					}
				})(),
			);
		}
		if (i < txs.length) await sleep(Math.max(0, Math.min(5, t0 + txs[i].k * interval - now())));
	}
	await Promise.race([Promise.all(pending), sleep(DRAIN_S * 1000)]);
	process.send({ type: 'results', txs: txs.map(({ proposal, ...rest }) => rest) }, () => {
		close(g);
		process.disconnect(); // lets this worker exit once the results are delivered
	});
}

// ---------- blocks ----------

class BlockMonitor {
	constructor(network) {
		this.network = network;
		this.blocks = new Map(); // number -> {number, tArrived, transactions, sizeBytes}
		this.errors = 0;
	}

	async start() {
		this.events = await this.network.getBlockEvents();
		(async () => {
			try {
				for await (const block of this.events) {
					const t = now();
					const number = Number(block.getHeader().getNumber());
					this.blocks.set(number, {
						number,
						tArrived: t,
						transactions: block.getData().getDataList().length,
						sizeBytes: block.serializeBinary().length,
					});
				}
			} catch (e) {
				if (!this.closed) {
					this.errors++;
					log('block events error:', e.message);
				}
			}
		})();
	}

	stop() {
		this.closed = true;
		this.events?.close();
	}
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

function summarize(meta, txs, blockMap) {
	// Our successful transactions per block, from commit statuses.
	const ours = new Map();
	for (const t of txs) if (t.block !== null) ours.set(t.block, (ours.get(t.block) ?? 0) + (t.success ? 1 : 0));
	const blocks = [...blockMap.values()].sort((a, b) => a.number - b.number).map((b) => ({
		...b,
		ours: ours.get(b.number) ?? 0,
	}));
	const loaded = blocks.filter((b) => b.ours > 0);
	let throughput = null;
	if (loaded.length > 0) {
		const first = blocks.indexOf(loaded[0]);
		const last = blocks.indexOf(loaded.at(-1));
		throughput = {};
		// Steady state, as for Substrate: drop the first and last loaded blocks and divide the
		// interior blocks' transactions by the time they cover (here, client arrival times).
		if (last - first >= 3) {
			const inner = blocks.slice(first + 1, last);
			const count = inner.reduce((a, b) => a + b.ours, 0);
			const spanS = (blocks[last - 1].tArrived - blocks[first].tArrived) / 1000;
			throughput.steady = { successfulTxs: count, blocks: inner.length, spanS, tps: count / spanS };
		}
	}
	const committed = txs.filter((t) => t.tCommitted !== null);
	const ok = committed.filter((t) => t.success);
	const intervals = [];
	for (let i = 1; i < loaded.length; i++) intervals.push((loaded[i].tArrived - loaded[i - 1].tArrived) / 1000);
	const errors = {};
	for (const t of txs) if (t.rpcError) errors[t.rpcError] = (errors[t.rpcError] ?? 0) + 1;
	const codes = {};
	for (const t of committed) if (!t.success) codes[t.code] = (codes[t.code] ?? 0) + 1;
	const commitLat = stats(ok.map((t) => (t.tCommitted - t.tSubmit) / 1000));
	const sub = txs.map((t) => t.tSubmit).filter((t) => t !== null);
	return {
		...meta,
		counts: {
			planned: TOTAL,
			submitted: sub.length,
			rpcRejected: txs.filter((t) => t.rpcError).length,
			included: committed.length,
			finalized: committed.length,
			dispatchSucceeded: ok.length,
			dispatchFailed: committed.length - ok.length,
			acceptedNotFinalized: txs.filter((t) => !t.rpcError && t.tCommitted === null).length,
		},
		rpcErrors: errors,
		invalidCodes: codes,
		offeredRateTps: RATE,
		achievedSubmitRateTps: sub.length / ((Math.max(...sub) - Math.min(...sub)) / 1000),
		throughput,
		latencyS: {
			inclusion: commitLat,
			finality: commitLat,
			endorse: stats(ok.map((t) => (t.tEndorsed - t.tSubmit) / 1000)),
			order: stats(ok.map((t) => (t.tOrdered - t.tEndorsed) / 1000)),
			commitWait: stats(ok.map((t) => (t.tCommitted - t.tOrdered) / 1000)),
		},
		blocksDuringLoad: {
			count: loaded.length,
			extrinsics: stats(loaded.map((b) => b.transactions)),
			sizeBytes: stats(loaded.map((b) => b.sizeBytes)),
		},
		blockIntervalS: stats(intervals),
		txBytes: stats(txs.map((t) => t.bytes)),
		blocks,
	};
}

function toCsv(rows, cols) {
	return [cols.join(','), ...rows.map((r) => cols.map((c) => r[c] ?? '').join(','))].join('\n') + '\n';
}

// ---------- coordinator ----------

async function coordinator() {
	mkdirSync(opt.out, { recursive: true });
	const patient = gateway(identity('org1', 'User1', 7051));
	const doctor = gateway(identity('org2', 'User1', 9051));
	const admin = gateway(identity('org1', 'Admin', 7051));

	log('setup: register patient, assign doctor role');
	const ids = await setup(patient, doctor, admin);

	log(`starting ${WORKERS} workers to pre-sign ${TOTAL} ${WORKLOAD} proposals`);
	const self = fileURLToPath(import.meta.url);
	const passthrough = ['network', 'rate', 'duration', 'workload', 'size', 'drain', 'workers'].flatMap((k) => [`--${k}`, String(opt[k])]);
	const children = Array.from({ length: WORKERS }, (_, i) =>
		fork(self, [...passthrough, '--worker-index', String(i)], { serialization: 'advanced' }),
	);
	const results = children.map(
		(c, i) =>
			new Promise((resolve, reject) => {
				c.on('message', (m) => m.type === 'results' && resolve(m.txs));
				c.on('exit', (code) => code !== 0 && reject(new Error(`worker ${i} exited with ${code}`)));
			}),
	);
	const ready = children.map((c) => new Promise((resolve) => c.on('message', (m) => m.type === 'ready' && resolve(m.count))));
	children.forEach((c) => c.send({ type: 'init', ...ids }));
	const counts = await Promise.all(ready);
	log(`pre-signed ${counts.reduce((a, b) => a + b, 0)} proposals`);

	const monitor = new BlockMonitor(patient.network);
	await monitor.start();

	const t0 = now() + 2000;
	const wallStart = Date.now() + 2000;
	log(`submitting at ${RATE} tx/s for ${DURATION} s from ${WORKERS} workers`);
	children.forEach((c) => c.send({ type: 'start', t0 }));
	const txs = (await Promise.all(results)).flat().sort((a, b) => a.k - b.k);
	await sleep(3000);
	monitor.stop();

	const monoElapsed = now() - t0;
	const wallElapsed = Date.now() - wallStart;
	const clock = {
		monotonicElapsedS: monoElapsed / 1000,
		wallElapsedS: wallElapsed / 1000,
		driftPct: ((wallElapsed - monoElapsed) / monoElapsed) * 100,
	};
	const meta = {
		label: opt.label,
		platform: 'fabric-2.5.16',
		workload: WORKLOAD,
		recordSizeBytes: WORKLOAD === 'record-onchain' ? SIZE : null,
		durationS: DURATION,
		workers: WORKERS,
		monitorErrors: monitor.errors,
		clock,
		startedAt: new Date(wallStart).toISOString(),
	};
	const { blocks, ...summary } = summarize(meta, txs, monitor.blocks);
	writeFileSync(`${opt.out}/summary.json`, JSON.stringify(summary, null, 2));
	writeFileSync(
		`${opt.out}/txs.csv`,
		toCsv(txs, ['k', 'txId', 'bytes', 'tSubmit', 'tEndorsed', 'tOrdered', 'tCommitted', 'rpcError', 'block', 'code', 'success']),
	);
	writeFileSync(`${opt.out}/blocks.csv`, toCsv(blocks, ['number', 'tArrived', 'transactions', 'ours', 'sizeBytes']));
	const c = summary.counts;
	log(
		`done: ${c.dispatchSucceeded}/${c.planned} succeeded, ${c.rpcRejected} rejected, ${c.dispatchFailed} invalid, ` +
			`${c.acceptedNotFinalized} not committed; steady TPS ${summary.throughput?.steady?.tps?.toFixed(1) ?? 'n/a'}; ` +
			`commit p50 ${summary.latencyS.finality?.p50?.toFixed(2) ?? 'n/a'} s; ` +
			`endorse p50 ${summary.latencyS.endorse?.p50?.toFixed(3) ?? 'n/a'} s; drift ${clock.driftPct.toFixed(3)} %`,
	);
	[patient, doctor, admin].forEach(close);
}

const main = opt['worker-index'] !== undefined ? () => worker(Number(opt['worker-index'])) : coordinator;
main().catch((e) => {
	console.error(e);
	process.exit(1);
});
