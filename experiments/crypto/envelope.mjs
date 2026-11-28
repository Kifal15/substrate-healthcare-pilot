// Client-side envelope encryption for medical records.
//
// The chain never sees plaintext or an unwrapped key. All of this runs in the client.
//
//   Record encryption   AES-256-GCM, random 256-bit record key, random 96-bit IV
//                       ciphertext = iv (12) || encrypted record || tag (16)
//   Key wrapping        ECIES per recipient:
//                         ephemeral X25519 key pair, ECDH with the recipient's X25519 public key,
//                         HKDF-SHA256(shared secret, salt = ephemeral pk || recipient pk,
//                                     info = "healthchain/key-wrap/v1") -> 256-bit KEK,
//                         AES-256-GCM(KEK, record key)
//                       wrapped key = ephemeral pk (32) || iv (12) || encrypted key (32) || tag (16)
//                       = 92 bytes, stored on-chain in AccessGrants
//   Content hash        BLAKE2-256(ciphertext), stored on-chain in RecordMeta.content_hash
//   Transaction signing sr25519 (Substrate default), done by the wallet, not here
//
// Key lifecycle: record keys are generated per record in the client and exist outside the
// client only in wrapped form. Recipients' X25519 private keys never leave their devices.
// Revocation removes the wrapped key from state; a recipient who already unwrapped it keeps the
// record key, so revocation must be followed by re-encryption under a new key if needed.

import { blake2AsU8a } from '@polkadot/util-crypto';
import {
	createCipheriv,
	createDecipheriv,
	createPublicKey,
	diffieHellman,
	generateKeyPairSync,
	hkdfSync,
	randomBytes,
} from 'node:crypto';

const INFO = Buffer.from('healthchain/key-wrap/v1');
// DER prefix for an X25519 SubjectPublicKeyInfo; the raw 32-byte key follows it.
const X25519_SPKI_PREFIX = Buffer.from('302a300506032b656e032100', 'hex');

function aesGcmEncrypt(key, plaintext) {
	const iv = randomBytes(12);
	const c = createCipheriv('aes-256-gcm', key, iv);
	const body = Buffer.concat([c.update(plaintext), c.final()]);
	return Buffer.concat([iv, body, c.getAuthTag()]);
}

function aesGcmDecrypt(key, blob) {
	const iv = blob.subarray(0, 12);
	const tag = blob.subarray(blob.length - 16);
	const d = createDecipheriv('aes-256-gcm', key, iv);
	d.setAuthTag(tag);
	return Buffer.concat([d.update(blob.subarray(12, blob.length - 16)), d.final()]);
}

function rawPublicKey(keyObject) {
	return keyObject.export({ type: 'spki', format: 'der' }).subarray(X25519_SPKI_PREFIX.length);
}

function publicKeyFromRaw(raw) {
	return createPublicKey({ key: Buffer.concat([X25519_SPKI_PREFIX, raw]), format: 'der', type: 'spki' });
}

function kek(shared, ephemeralPk, recipientPk) {
	return Buffer.from(hkdfSync('sha256', shared, Buffer.concat([ephemeralPk, recipientPk]), INFO, 32));
}

/** A recipient's X25519 key pair. `publicKey` is the raw 32 bytes to publish. */
export function generateRecipientKeys() {
	const { publicKey, privateKey } = generateKeyPairSync('x25519');
	return { publicKey: rawPublicKey(publicKey), privateKey };
}

/** Encrypt a record under a fresh key. Returns the key, ciphertext and on-chain content hash. */
export function encryptRecord(plaintext) {
	const recordKey = randomBytes(32);
	const ciphertext = aesGcmEncrypt(recordKey, plaintext);
	return { recordKey, ciphertext, contentHash: blake2AsU8a(ciphertext, 256) };
}

export function decryptRecord(recordKey, ciphertext) {
	return aesGcmDecrypt(recordKey, ciphertext);
}

/** Wrap a record key for one recipient (92 bytes). */
export function wrapKey(recordKey, recipientPublicKey) {
	const eph = generateKeyPairSync('x25519');
	const ephPk = rawPublicKey(eph.publicKey);
	const shared = diffieHellman({ privateKey: eph.privateKey, publicKey: publicKeyFromRaw(recipientPublicKey) });
	return Buffer.concat([ephPk, aesGcmEncrypt(kek(shared, ephPk, recipientPublicKey), recordKey)]);
}

/** Unwrap a record key with the recipient's private key. Throws if it was not wrapped for them. */
export function unwrapKey(wrapped, recipient) {
	const ephPk = wrapped.subarray(0, 32);
	const shared = diffieHellman({ privateKey: recipient.privateKey, publicKey: publicKeyFromRaw(ephPk) });
	return aesGcmDecrypt(kek(shared, ephPk, recipient.publicKey), wrapped.subarray(32));
}

/** True if `ciphertext` matches the on-chain content hash. */
export function verifyContentHash(ciphertext, contentHash) {
	return Buffer.from(blake2AsU8a(ciphertext, 256)).equals(Buffer.from(contentHash));
}
