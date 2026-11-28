#!/usr/bin/env node
// E4c: what can the privileged sudo key do to stored data, and what can it not do?
//
// The original paper reported that an authority "deleted historical block data". This test
// repeats the scenario precisely. A patient stores an on-chain record; the sudo key (root) then
// removes that record's ciphertext from state with system.killStorage. We check:
//   - only root can do this (the same call from the patient is rejected);
//   - the ciphertext is gone from current state;
//   - the finalized history is unchanged: every block hash up to the storing block is the same
//     before and after, and the storing block's body still contains the ciphertext;
//   - the deletion itself is recorded on-chain: a sudo(killStorage) extrinsic signed by the sudo
//     key, with a Sudid event.
//
// Usage: node sudo_delete.mjs [--endpoint ws://127.0.0.1:9944] [--out dir]

import { ApiPromise, Keyring, WsProvider } from '@polkadot/api';
import { u8aToHex } from '@polkadot/util';
import { blake2AsHex, cryptoWaitReady } from '@polkadot/util-crypto';
import { randomBytes } from 'node:crypto';
import { mkdirSync, writeFileSync } from 'node:fs';
import { parseArgs } from 'node:util';
import { canonicalHashes, eventData, send } from '../lib/chain.mjs';

const { values: opt } = parseArgs({
	options: {
		endpoint: { type: 'string', default: 'ws://127.0.0.1:9944' },
		out: { type: 'string', default: './sudo-out' },
	},
});
const ZERO = '0x' + '00'.repeat(32);
const log = (...a) => console.log(new Date().toISOString(), ...a);

async function main() {
	await cryptoWaitReady();
	mkdirSync(opt.out, { recursive: true });
	const api = await ApiPromise.create({ provider: new WsProvider(opt.endpoint), noInitWarn: true });
	const keyring = new Keyring({ type: 'sr25519' });
	const root = keyring.addFromUri('//Alice'); // the chain's sudo key in these presets
	const patient = keyring.addFromUri('//e4//patient');

	log('setup: fund and register patient');
	await send(api, api.tx.sudo.sudo(api.tx.balances.forceSetBalance(patient.address, 10n ** 18n)), root);
	await send(api, api.tx.healthcare.registerPatient(ZERO), patient);

	log('patient stores an on-chain record');
	const ciphertext = randomBytes(1024);
	const stored = await send(
		api,
		api.tx.healthcare.addRecordOnchain(patient.address, blake2AsHex(ciphertext, 256), u8aToHex(ciphertext)),
		patient,
	);
	const id = eventData(stored.events, 'healthcare', 'RecordAdded')[0].toNumber();
	const storeNumber = (await api.rpc.chain.getHeader(stored.blockHash)).number.toNumber();
	const key = api.query.healthcare.recordCiphertext.key(id);
	const hashesBefore = await canonicalHashes(api, storeNumber);

	log('the patient (not root) tries the same privileged call');
	let nonRootRejected = null;
	try {
		await send(api, api.tx.sudo.sudo(api.tx.system.killStorage([key])), patient);
		nonRootRejected = false;
	} catch (e) {
		nonRootRejected = e.message;
	}

	log('root removes the ciphertext from state with sudo(system.killStorage)');
	const killed = await send(api, api.tx.sudo.sudo(api.tx.system.killStorage([key])), root);
	const sudid = eventData(killed.events, 'sudo', 'Sudid')[0];
	const killBlock = await api.rpc.chain.getBlock(killed.blockHash);
	const killExt = killBlock.block.extrinsics.find(
		(x) => x.method.section === 'sudo' && x.method.args[0]?.section === 'system' && x.method.args[0]?.method === 'killStorage',
	);

	// Wait one more finalized block so the comparison covers a chain that has moved on.
	const target = (await api.rpc.chain.getHeader(killed.blockHash)).number.toNumber() + 1;
	while ((await api.rpc.chain.getHeader(await api.rpc.chain.getFinalizedHead())).number.toNumber() < target) {
		await new Promise((r) => setTimeout(r, 1000));
	}
	const hashesAfter = await canonicalHashes(api, storeNumber);
	const storeBody = (await api.rpc.chain.getBlock(stored.blockHash)).block.extrinsics.find(
		(x) => x.method.section === 'healthcare' && x.method.method === 'addRecordOnchain',
	);

	const report = {
		record: { id, ciphertextBytes: ciphertext.length, storedInBlock: storeNumber },
		privilege: { nonRootCallRejectedWith: nonRootRejected },
		afterKillStorage: {
			ciphertextInState: (await api.query.healthcare.recordCiphertext(id)).isSome,
			// killStorage removed only the key it was given; the record's metadata is untouched.
			recordMetaInState: (await api.query.healthcare.records(id)).isSome,
		},
		history: {
			blocksCompared: storeNumber + 1,
			allBlockHashesUnchanged: hashesBefore.every((h, i) => h === hashesAfter[i]),
			storingBlockStillContainsCiphertext: storeBody?.toHex().includes(u8aToHex(ciphertext).slice(2)) ?? false,
		},
		audit: {
			deletionBlock: (await api.rpc.chain.getHeader(killed.blockHash)).number.toNumber(),
			deletionExtrinsicFound: Boolean(killExt),
			signedBy: killExt?.signer.toString() ?? null,
			signerIsSudoKey: killExt?.signer.toString() === root.address,
			sudidResult: sudid.toHuman(),
		},
	};
	writeFileSync(`${opt.out}/sudo_delete.json`, JSON.stringify(report, null, 2));
	console.log(JSON.stringify(report, null, 2));
	await api.disconnect();
}

main().catch((e) => {
	console.error(e);
	process.exit(1);
});
