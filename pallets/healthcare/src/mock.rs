use crate as pallet_healthcare;
use frame_support::{derive_impl, traits::ConstU32};
use frame_system::EnsureRoot;
use sp_runtime::BuildStorage;

type Block = frame_system::mocking::MockBlock<Test>;

#[frame_support::runtime]
mod runtime {
	#[runtime::runtime]
	#[runtime::derive(
		RuntimeCall,
		RuntimeEvent,
		RuntimeError,
		RuntimeOrigin,
		RuntimeFreezeReason,
		RuntimeHoldReason,
		RuntimeSlashReason,
		RuntimeLockId,
		RuntimeTask,
		RuntimeViewFunction
	)]
	pub struct Test;

	#[runtime::pallet_index(0)]
	pub type System = frame_system::Pallet<Test>;

	#[runtime::pallet_index(1)]
	pub type Balances = pallet_balances::Pallet<Test>;

	#[runtime::pallet_index(2)]
	pub type Healthcare = pallet_healthcare::Pallet<Test>;
}

#[derive_impl(frame_system::config_preludes::TestDefaultConfig)]
impl frame_system::Config for Test {
	type Block = Block;
	type AccountData = pallet_balances::AccountData<u64>;
}

#[derive_impl(pallet_balances::config_preludes::TestDefaultConfig)]
impl pallet_balances::Config for Test {
	type AccountStore = System;
}

impl pallet_healthcare::Config for Test {
	type RuntimeEvent = RuntimeEvent;
	type Currency = Balances;
	type AdminOrigin = EnsureRoot<u64>;
	type MaxRecordLen = ConstU32<1024>;
	type MaxLocatorLen = ConstU32<128>;
	type MaxWrappedKeyLen = ConstU32<128>;
	type MaxGrantsPerRecord = ConstU32<8>;
	type WeightInfo = ();
}

pub const PATIENT: u64 = 1;
pub const DOCTOR: u64 = 2;
pub const INSURER: u64 = 3;
pub const ADMIN: u64 = 4;
pub const OTHER: u64 = 5;
pub const INITIAL_BALANCE: u64 = 1_000_000;

// Build genesis storage according to the mock runtime.
pub fn new_test_ext() -> sp_io::TestExternalities {
	let mut storage = frame_system::GenesisConfig::<Test>::default().build_storage().unwrap();
	pallet_balances::GenesisConfig::<Test> {
		balances: [PATIENT, DOCTOR, INSURER, ADMIN, OTHER]
			.iter()
			.map(|a| (*a, INITIAL_BALANCE))
			.collect(),
		..Default::default()
	}
	.assimilate_storage(&mut storage)
	.unwrap();
	let mut ext: sp_io::TestExternalities = storage.into();
	ext.execute_with(|| System::set_block_number(1));
	ext
}
