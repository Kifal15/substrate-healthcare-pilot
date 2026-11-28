//! Benchmarking setup for pallet-healthcare.
//!
//! Each benchmark sets up the worst case its extrinsic can hit (all role checks pass, the
//! longest storage path is taken, bounded inputs at their maximum where they are a component).

use super::*;

#[allow(unused)]
use crate::Pallet as Healthcare;
use alloc::vec;
use frame_benchmarking::v2::*;
use frame_support::{
	traits::{
		fungible::{Inspect, Mutate},
		EnsureOrigin, Get,
	},
	BoundedVec,
};
use frame_system::RawOrigin;
use sp_runtime::traits::Saturating;

const SEED: u32 = 0;
const H: ContentHash = [7u8; 32];

fn set_role<T: Config>(who: &T::AccountId, role: Role) {
	Profiles::<T>::insert(who, Profile { role, profile_hash: H });
}

fn fund<T: Config>(who: &T::AccountId) {
	let amount = T::Currency::minimum_balance().saturating_mul(1_000_000u32.into());
	T::Currency::set_balance(who, amount);
}

fn unit<T: Config>() -> BalanceOf<T> {
	T::Currency::minimum_balance().saturating_mul(10u32.into())
}

fn text(len: usize) -> AssetText {
	vec![b'a'; len].try_into().unwrap()
}

fn bytes<S: Get<u32>>(len: u32) -> BoundedVec<u8, S> {
	vec![1u8; len as usize].try_into().unwrap()
}

/// A registered patient and a doctor they have consented to.
fn patient_and_doctor<T: Config>() -> (T::AccountId, T::AccountId) {
	let patient: T::AccountId = whitelisted_caller();
	let doctor: T::AccountId = account("doctor", 0, SEED);
	set_role::<T>(&patient, Role::Patient);
	set_role::<T>(&doctor, Role::Doctor);
	Consents::<T>::insert(&patient, &doctor, ());
	(patient, doctor)
}

/// Insert a bill issued by `doctor` to `patient` directly into storage.
fn insert_bill<T: Config>(patient: &T::AccountId, doctor: &T::AccountId, amount: BalanceOf<T>) {
	let id = NextBillId::<T>::get();
	Bills::<T>::insert(
		id,
		Bill { patient: patient.clone(), issuer: doctor.clone(), amount, paid: 0u32.into() },
	);
	NextBillId::<T>::put(id + 1);
}

fn insert_record<T: Config>(patient: &T::AccountId, storage: RecordStorage) -> RecordId {
	let id = NextRecordId::<T>::get();
	Records::<T>::insert(
		id,
		RecordMeta {
			patient: patient.clone(),
			author: patient.clone(),
			content_hash: H,
			storage,
			created_at: frame_system::Pallet::<T>::block_number(),
		},
	);
	NextRecordId::<T>::put(id + 1);
	id
}

#[benchmarks]
mod benchmarks {
	use super::*;

	#[benchmark]
	fn register_patient() {
		let caller: T::AccountId = whitelisted_caller();
		#[extrinsic_call]
		_(RawOrigin::Signed(caller.clone()), H);
		assert_eq!(Profiles::<T>::get(&caller).unwrap().role, Role::Patient);
	}

	#[benchmark]
	fn assign_role() -> Result<(), BenchmarkError> {
		let origin = T::AdminOrigin::try_successful_origin().map_err(|_| BenchmarkError::Weightless)?;
		let who: T::AccountId = account("doctor", 0, SEED);
		#[extrinsic_call]
		_(origin as T::RuntimeOrigin, who.clone(), Role::Doctor, H);
		assert_eq!(Profiles::<T>::get(&who).unwrap().role, Role::Doctor);
		Ok(())
	}

	#[benchmark]
	fn update_profile() {
		let caller: T::AccountId = whitelisted_caller();
		set_role::<T>(&caller, Role::Patient);
		#[extrinsic_call]
		_(RawOrigin::Signed(caller.clone()), [9u8; 32]);
		assert_eq!(Profiles::<T>::get(&caller).unwrap().profile_hash, [9u8; 32]);
	}

	#[benchmark]
	fn deregister() {
		let caller: T::AccountId = whitelisted_caller();
		set_role::<T>(&caller, Role::Patient);
		#[extrinsic_call]
		_(RawOrigin::Signed(caller.clone()));
		assert!(Profiles::<T>::get(&caller).is_none());
	}

	#[benchmark]
	fn schedule_appointment() {
		let (patient, doctor) = patient_and_doctor::<T>();
		#[extrinsic_call]
		_(RawOrigin::Signed(patient), doctor, H, 1_700_000_000u64);
		assert!(Appointments::<T>::get(0).is_some());
	}

	#[benchmark]
	fn approve_appointment() {
		let (patient, doctor) = patient_and_doctor::<T>();
		Healthcare::<T>::schedule_appointment(
			RawOrigin::Signed(patient).into(),
			doctor.clone(),
			H,
			0,
		)
		.unwrap();
		#[extrinsic_call]
		_(RawOrigin::Signed(doctor), 0);
		assert_eq!(Appointments::<T>::get(0).unwrap().status, AppointmentStatus::Approved);
	}

	#[benchmark]
	fn reject_appointment() {
		let (patient, doctor) = patient_and_doctor::<T>();
		Healthcare::<T>::schedule_appointment(
			RawOrigin::Signed(patient).into(),
			doctor.clone(),
			H,
			0,
		)
		.unwrap();
		#[extrinsic_call]
		_(RawOrigin::Signed(doctor), 0);
		assert_eq!(Appointments::<T>::get(0).unwrap().status, AppointmentStatus::Rejected);
	}

	#[benchmark]
	fn generate_bill() {
		let (patient, doctor) = patient_and_doctor::<T>();
		#[extrinsic_call]
		_(RawOrigin::Signed(doctor), patient, unit::<T>());
		assert!(Bills::<T>::get(0).is_some());
	}

	#[benchmark]
	fn pay_bill() {
		let (patient, doctor) = patient_and_doctor::<T>();
		fund::<T>(&patient);
		fund::<T>(&doctor);
		insert_bill::<T>(&patient, &doctor, unit::<T>());
		#[extrinsic_call]
		_(RawOrigin::Signed(patient), 0, unit::<T>());
		assert_eq!(Bills::<T>::get(0).unwrap().paid, unit::<T>());
	}

	#[benchmark]
	fn claim_insurance() {
		let (patient, doctor) = patient_and_doctor::<T>();
		let insurer: T::AccountId = account("insurer", 0, SEED);
		set_role::<T>(&insurer, Role::Insurer);
		insert_bill::<T>(&patient, &doctor, unit::<T>());
		#[extrinsic_call]
		_(RawOrigin::Signed(patient), 0, insurer, unit::<T>(), H);
		assert!(Claims::<T>::get(0).is_some());
	}

	#[benchmark]
	fn decide_claim() {
		let (patient, doctor) = patient_and_doctor::<T>();
		let insurer: T::AccountId = account("insurer", 0, SEED);
		set_role::<T>(&insurer, Role::Insurer);
		fund::<T>(&insurer);
		fund::<T>(&doctor);
		insert_bill::<T>(&patient, &doctor, unit::<T>());
		Healthcare::<T>::claim_insurance(
			RawOrigin::Signed(patient).into(),
			0,
			insurer.clone(),
			unit::<T>(),
			H,
		)
		.unwrap();
		// Approval is the expensive branch (it transfers funds).
		#[extrinsic_call]
		_(RawOrigin::Signed(insurer), 0, true);
		assert_eq!(Claims::<T>::get(0).unwrap().status, ClaimStatus::Approved);
	}

	#[benchmark]
	fn register_asset() {
		let (_, doctor) = patient_and_doctor::<T>();
		let max = MAX_ASSET_TEXT_LEN as usize;
		#[extrinsic_call]
		_(RawOrigin::Signed(doctor), text(max), 10, text(max), AssetStatus::Available);
		assert!(Assets::<T>::get(0).is_some());
	}

	#[benchmark]
	fn update_asset() {
		let (_, doctor) = patient_and_doctor::<T>();
		let max = MAX_ASSET_TEXT_LEN as usize;
		Healthcare::<T>::register_asset(
			RawOrigin::Signed(doctor.clone()).into(),
			text(max),
			10,
			text(1),
			AssetStatus::Available,
		)
		.unwrap();
		#[extrinsic_call]
		_(RawOrigin::Signed(doctor), 0, 5, text(max), AssetStatus::InUse);
		assert_eq!(Assets::<T>::get(0).unwrap().status, AssetStatus::InUse);
	}

	#[benchmark]
	fn remove_asset() {
		let (_, doctor) = patient_and_doctor::<T>();
		let max = MAX_ASSET_TEXT_LEN as usize;
		Healthcare::<T>::register_asset(
			RawOrigin::Signed(doctor.clone()).into(),
			text(max),
			10,
			text(max),
			AssetStatus::Available,
		)
		.unwrap();
		#[extrinsic_call]
		_(RawOrigin::Signed(doctor), 0);
		assert!(Assets::<T>::get(0).is_none());
	}

	#[benchmark]
	fn grant_consent() {
		let (patient, doctor) = patient_and_doctor::<T>();
		Consents::<T>::remove(&patient, &doctor);
		#[extrinsic_call]
		_(RawOrigin::Signed(patient.clone()), doctor.clone());
		assert!(Consents::<T>::contains_key(&patient, &doctor));
	}

	#[benchmark]
	fn revoke_consent() {
		let (patient, doctor) = patient_and_doctor::<T>();
		#[extrinsic_call]
		_(RawOrigin::Signed(patient.clone()), doctor.clone());
		assert!(!Consents::<T>::contains_key(&patient, &doctor));
	}

	/// Doctor writing for a consenting patient is the longer path (extra role and consent reads).
	#[benchmark]
	fn add_record_onchain(l: Linear<1, { T::MaxRecordLen::get() }>) {
		let (patient, doctor) = patient_and_doctor::<T>();
		#[extrinsic_call]
		_(RawOrigin::Signed(doctor), patient, H, bytes::<T::MaxRecordLen>(l));
		assert_eq!(RecordCiphertext::<T>::get(0).unwrap().len() as u32, l);
	}

	#[benchmark]
	fn add_record_offchain(l: Linear<1, { T::MaxLocatorLen::get() }>) {
		let (patient, doctor) = patient_and_doctor::<T>();
		#[extrinsic_call]
		_(RawOrigin::Signed(doctor), patient, H, bytes::<T::MaxLocatorLen>(l));
		assert_eq!(RecordLocator::<T>::get(0).unwrap().len() as u32, l);
	}

	#[benchmark]
	fn grant_access() {
		let (patient, doctor) = patient_and_doctor::<T>();
		let id = insert_record::<T>(&patient, RecordStorage::OffChain);
		let key = bytes::<T::MaxWrappedKeyLen>(T::MaxWrappedKeyLen::get());
		#[extrinsic_call]
		_(RawOrigin::Signed(patient), id, doctor.clone(), key);
		assert!(AccessGrants::<T>::contains_key(id, &doctor));
	}

	#[benchmark]
	fn revoke_access() {
		let (patient, doctor) = patient_and_doctor::<T>();
		let id = insert_record::<T>(&patient, RecordStorage::OffChain);
		let key = bytes::<T::MaxWrappedKeyLen>(T::MaxWrappedKeyLen::get());
		Healthcare::<T>::grant_access(RawOrigin::Signed(patient.clone()).into(), id, doctor.clone(), key)
			.unwrap();
		#[extrinsic_call]
		_(RawOrigin::Signed(patient), id, doctor.clone());
		assert!(!AccessGrants::<T>::contains_key(id, &doctor));
	}

	/// Worst case: a maximum-size on-chain ciphertext with `g` access grants to clear.
	#[benchmark]
	fn erase_record(g: Linear<0, { T::MaxGrantsPerRecord::get() }>) {
		let (patient, _) = patient_and_doctor::<T>();
		let id = insert_record::<T>(&patient, RecordStorage::OnChain);
		RecordCiphertext::<T>::insert(id, bytes::<T::MaxRecordLen>(T::MaxRecordLen::get()));
		let key = bytes::<T::MaxWrappedKeyLen>(T::MaxWrappedKeyLen::get());
		for i in 0..g {
			let grantee: T::AccountId = account("grantee", i, SEED);
			AccessGrants::<T>::insert(id, &grantee, key.clone());
		}
		GrantCount::<T>::insert(id, g);
		#[extrinsic_call]
		_(RawOrigin::Signed(patient), id);
		assert!(Records::<T>::get(id).is_none());
		assert_eq!(GrantCount::<T>::get(id), 0);
	}

	impl_benchmark_test_suite!(Healthcare, crate::mock::new_test_ext(), crate::mock::Test);
}
