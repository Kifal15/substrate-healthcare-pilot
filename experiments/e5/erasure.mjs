#!/usr/bin/env node
// E5c: what does erase_record remove, and what survives?
//
// On a running chain, a patient stores the same encrypted record twice: once on-chain
// (ciphertext in state) and once off-chain (ciphertext in an external store, hash + locator
// on-chain), and grants a doctor access to both. The doctor reads both. The patient then erases
// both records and the off-chain blob is deleted. We then check, for each mode:
//   - current state: record, ciphertext/locator and access grants are gone;
//   - block history: what the finalized block bodies still contain;
//   - recoverability: can the doctor (who holds a private key) still recover the plaintext
//     from block history alone?
//
// Usage: node erasure.mjs [--endpoint ws://127.0.0.1:9944] [--size 4096] [--out dir]

import { ApiPromise, Keyring, WsProvider } from '@polkadot/api';
import { u8aToHex } from '@polkadot/util';
import { cryptoWaitReady } from '@polkadot/util-crypto';
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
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
	options: {
		endpoint: { type: 'string', default: 'ws://127.0.0.1:9944' },
		size: { type: 'string', default: '4096' },
		out: { type: 'string', default: './erasure-out' },
	},
});
const ZERO = '0x' + '00'.repeat(32);
const log = (...a) => console.log(new Date().toISOString(), ...a);

// Submit and wait for finality; return the finalized block hash and this extrinsic's events.
function send(api, tx, signer) {
	return new Promise((resolve, reject) => {
		let unsub;
		tx.signAndSend(signer, ({ status, events, dispatchError }) => {
			if (dispatchError) {
				unsub?.();
				const msg = dispatchError.isModule
					? (({ section, name }) => `${section}.${name}`)(api.registry.findMetaError(dispatchError.asModule))
					: dispatchError.toString();
				reject(new Error(msg));
			} else if (status.isFinalized) {
				unsub?.();
				resolve({ blockHash: status.asFinalized.toHex(), events });
			}
		})
			.then((u) => (unsub = u))
			.catch(reject);
	});
}

function eventData(api, events, section, method) {
	const e = events.find(({ event }) => event.section === section && event.method === method);
	if (!e) throw new Error(`no ${section}.${method} event`);
	return e.event.data;
}

/** Find the extrinsic in `blockHash` whose call is section.method, and return its hex. */
async function extrinsicHex(api, blockHash, section, method) {
	const block = await api.rpc.chain.getBlock(blockHash);
	const ext = block.block.extrinsics.find((x) => x.method.section === section && x.method.method === method);
	return ext ? ext.toHex() : null;
}

/** Raw bytes of argument `index` of the section.method extrinsic in `blockHash` (history only). */
async function extrinsicBytesArg(api, blockHash, section, method, index) {
	const block = await api.rpc.chain.getBlock(blockHash);
	const ext = block.block.extrinsics.find((x) => x.method.section === section && x.method.method === method);
	if (!ext) throw new Error(`no ${section}.${method} in ${blockHash}`);
	// Bytes.toU8a(true) drops the SCALE length prefix.
	return Buffer.from(ext.method.args[index].toU8a(true));
}

async function main() {
	await cryptoWaitReady();
	mkdirSync(opt.out, { recursive: true });
	const store = `${opt.out}/offchain-store`;
	mkdirSync(store, { recursive: true });
	const api = await ApiPromise.create({ provider: new WsProvider(opt.endpoint), noInitWarn: true });
	const keyring = new Keyring({ type: 'sr25519' });
	const alice = keyring.addFromUri('//Alice');
	const patient = keyring.addFromUri('//e5//patient');
	const doctor = keyring.addFromUri('//e5//doctor');
	const doctorBox = generateRecipientKeys(); // doctor's X25519 keys, held on the doctor's device

	log('setup: fund accounts, assign doctor role, register patient');
	const fund = (a) => api.tx.sudo.sudo(api.tx.balances.forceSetBalance(a.address, 10n ** 18n));
	await send(api, fund(patient), alice);
	await send(api, fund(doctor), alice);
	await send(api, api.tx.sudo.sudo(api.tx.healthcare.assignRole(doctor.address, 'Doctor', ZERO)), alice);
	await send(api, api.tx.healthcare.registerPatient(ZERO), patient);

	// A synthetic record (no real patient data), padded to the requested size.
	const size = Number(opt.size);
	const header = JSON.stringify({
		resourceType: 'Observation',
		subject: 'synthetic-patient-001',
		code: 'HbA1c',
		value: '6.1 %',
		note: 'synthetic test record',
	});
	const plaintext = Buffer.alloc(size - 28, ' ');
	plaintext.write(header);
	const { recordKey, ciphertext, contentHash } = encryptRecord(plaintext);
	const wrapped = wrapKey(recordKey, doctorBox.publicKey);
	const hashHex = u8aToHex(contentHash);
	log(`record: plaintext ${plaintext.length} B, ciphertext ${ciphertext.length} B, wrapped key ${wrapped.length} B`);

	log('store on-chain record');
	// Byte arguments go in as hex: polkadot.js decodes a raw Uint8Array passed as Bytes as if it
	// were already SCALE-encoded.
	const on = await send(api, api.tx.healthcare.addRecordOnchain(patient.address, hashHex, u8aToHex(ciphertext)), patient);
	const onId = eventData(api, on.events, 'healthcare', 'RecordAdded')[0].toNumber();

	log('store off-chain record');
	const blobPath = `${store}/${hashHex.slice(2)}.bin`;
	writeFileSync(blobPath, ciphertext);
	const locator = `file://offchain-store/${hashHex.slice(2)}.bin`;
	const off = await send(api, api.tx.healthcare.addRecordOffchain(patient.address, hashHex, locator), patient);
	const offId = eventData(api, off.events, 'healthcare', 'RecordAdded')[0].toNumber();

	log('grant doctor access to both');
	const gOn = await send(api, api.tx.healthcare.grantAccess(onId, doctor.address, u8aToHex(wrapped)), patient);
	const gOff = await send(api, api.tx.healthcare.grantAccess(offId, doctor.address, u8aToHex(wrapped)), patient);

	log('doctor reads both records before erasure');
	const readOnchain = async () => {
		const ct = (await api.query.healthcare.recordCiphertext(onId)).unwrap();
		const w = (await api.query.healthcare.accessGrants(onId, doctor.address)).unwrap();
		return decryptRecord(unwrapKey(Buffer.from(w), doctorBox), Buffer.from(ct)).equals(plaintext);
	};
	const readOffchain = async () => {
		const meta = (await api.query.healthcare.records(offId)).unwrap();
		const blob = readFileSync(blobPath);
		const w = (await api.query.healthcare.accessGrants(offId, doctor.address)).unwrap();
		return (
			verifyContentHash(blob, meta.contentHash) &&
			decryptRecord(unwrapKey(Buffer.from(w), doctorBox), blob).equals(plaintext)
		);
	};
	const before = { onchainReadable: await readOnchain(), offchainReadable: await readOffchain() };

	// A different X25519 key must not be able to unwrap.
	let strangerRejected = false;
	try {
		unwrapKey(wrapped, generateRecipientKeys());
	} catch {
		strangerRejected = true;
	}

	log('patient erases both records; off-chain blob is deleted');
	const eOn = await send(api, api.tx.healthcare.eraseRecord(onId), patient);
	const eOff = await send(api, api.tx.healthcare.eraseRecord(offId), patient);
	rmSync(blobPath);

	log('check current state');
	const state = {
		onchain: {
			record: (await api.query.healthcare.records(onId)).isSome,
			ciphertext: (await api.query.healthcare.recordCiphertext(onId)).isSome,
			grant: (await api.query.healthcare.accessGrants(onId, doctor.address)).isSome,
		},
		offchain: {
			record: (await api.query.healthcare.records(offId)).isSome,
			locator: (await api.query.healthcare.recordLocator(offId)).isSome,
			grant: (await api.query.healthcare.accessGrants(offId, doctor.address)).isSome,
		},
	};

	log('check block history');
	const ctHex = u8aToHex(ciphertext).slice(2);
	const wrappedHex = u8aToHex(wrapped).slice(2);
	const onBody = await extrinsicHex(api, on.blockHash, 'healthcare', 'addRecordOnchain');
	const offBody = await extrinsicHex(api, off.blockHash, 'healthcare', 'addRecordOffchain');
	const gOnBody = await extrinsicHex(api, gOn.blockHash, 'healthcare', 'grantAccess');
	const gOffBody = await extrinsicHex(api, gOff.blockHash, 'healthcare', 'grantAccess');
	const history = {
		onchain: { ciphertextInBlockBody: onBody.includes(ctHex), wrappedKeyInBlockBody: gOnBody.includes(wrappedHex) },
		offchain: {
			ciphertextInBlockBody: offBody.includes(ctHex),
			wrappedKeyInBlockBody: gOffBody.includes(wrappedHex),
			contentHashInBlockBody: offBody.includes(hashHex.slice(2)),
			locatorInBlockBody: offBody.includes(Buffer.from(locator).toString('hex')),
		},
	};

	// Historical state is also still readable at the block where the record was stored, until
	// the node prunes that state (default: last 256 blocks; block bodies are kept).
	const historicalState = {
		ciphertextAtStoreBlock: (await api.query.healthcare.recordCiphertext.at(on.blockHash, onId)).isSome,
	};

	log('can the doctor recover plaintext from block history alone?');
	// grant_access(record_id, grantee, wrapped_key): wrapped key is argument 2.
	// add_record_onchain(patient, content_hash, ciphertext): ciphertext is argument 2.
	const recover = async (grantBlock, getCiphertext) => {
		try {
			const w = await extrinsicBytesArg(api, grantBlock, 'healthcare', 'grantAccess', 2);
			const ct = await getCiphertext();
			return { recovered: decryptRecord(unwrapKey(w, doctorBox), ct).equals(plaintext) };
		} catch (e) {
			return { recovered: false, reason: String(e.message ?? e).slice(0, 160) };
		}
	};
	const recoverable = {
		onchain: await recover(gOn.blockHash, () =>
			extrinsicBytesArg(api, on.blockHash, 'healthcare', 'addRecordOnchain', 2),
		),
		// The off-chain block body holds only the hash and locator; the blob itself is gone.
		offchain: await recover(gOff.blockHash, async () => readFileSync(blobPath)),
	};

	const [finHead, header0] = await Promise.all([api.rpc.chain.getFinalizedHead(), api.rpc.chain.getHeader()]);
	const report = {
		recordSizeBytes: { plaintext: plaintext.length, ciphertext: ciphertext.length, wrappedKey: wrapped.length },
		blocks: {
			onchainStored: on.blockHash,
			offchainStored: off.blockHash,
			erased: [eOn.blockHash, eOff.blockHash],
			bestNumber: header0.number.toNumber(),
			finalized: finHead.toHex(),
		},
		beforeErasure: { ...before, strangerKeyRejected: strangerRejected },
		afterErasure: { stateStillPresent: state, blockHistory: history, historicalState, recoverableFromHistory: recoverable },
	};
	writeFileSync(`${opt.out}/erasure.json`, JSON.stringify(report, null, 2));
	console.log(JSON.stringify(report, null, 2));
	await api.disconnect();
}

main().catch((e) => {
	console.error(e);
	process.exit(1);
});
