'use strict';

// Caliper workload: the same off-chain record write as loadgen-fabric.mjs's record-offchain.
// Each worker registers User1@org1 as a patient if needed and learns the patient ID with a
// read-only MyID query. The workers' concurrent registrations conflict under MVCC (status 11);
// one commits, which is all that is needed.

const crypto = require('crypto');
const { WorkloadModuleBase } = require('@hyperledger/caliper-core');

class AddRecordOffchain extends WorkloadModuleBase {
	async initializeWorkloadModule(workerIndex, totalWorkers, roundIndex, roundArguments, sutAdapter, sutContext) {
		await super.initializeWorkloadModule(workerIndex, totalWorkers, roundIndex, roundArguments, sutAdapter, sutContext);
		this.counter = 0;
		if (roundIndex === 0) {
			await this.sutAdapter.sendRequests({
				contractId: 'healthcare',
				contractFunction: 'RegisterPatient',
				contractArguments: ['00'.repeat(32)],
				invokerIdentity: 'User1',
				readOnly: false,
			});
		}
		const res = await this.sutAdapter.sendRequests({
			contractId: 'healthcare',
			contractFunction: 'MyID',
			contractArguments: [],
			invokerIdentity: 'User1',
			readOnly: true,
		});
		// GetResult() is raw bytes; Uint8Array.toString() would give "101,68,...".
		this.patientId = Buffer.from(res.GetResult()).toString('utf8');
	}

	async submitTransaction() {
		const k = `${this.workerIndex}-${this.roundIndex}-${this.counter++}`;
		const contentHash = crypto.createHash('sha256').update(`caliper-${k}`).digest('hex');
		const locator = 'ipfs://' + crypto.createHash('sha256').update(`cid-${k}`).digest('hex').slice(0, 52);
		await this.sutAdapter.sendRequests({
			contractId: 'healthcare',
			contractFunction: 'AddRecordOffchain',
			contractArguments: [this.patientId, contentHash, locator],
			invokerIdentity: 'User1',
			readOnly: false,
		});
	}
}

module.exports.createWorkloadModule = () => new AddRecordOffchain();
