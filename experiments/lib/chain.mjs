// Small helpers shared by the scripted experiments.

/**
 * Sign, submit and wait until the extrinsic is finalized. Resolves with the finalized block
 * hash and the extrinsic's events; rejects with the module error name if dispatch failed.
 */
export function send(api, tx, signer) {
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

/** The data of the first section.method event in `events`. */
export function eventData(events, section, method) {
	const e = events.find(({ event }) => event.section === section && event.method === method);
	if (!e) throw new Error(`no ${section}.${method} event`);
	return e.event.data;
}

/** Canonical block hashes for blocks 0..last. */
export async function canonicalHashes(api, last) {
	const out = [];
	for (let n = 0; n <= last; n++) out.push((await api.rpc.chain.getBlockHash(n)).toHex());
	return out;
}
