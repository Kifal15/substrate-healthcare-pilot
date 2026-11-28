use crate::{mock::*, *};
use frame_support::{assert_noop, assert_ok, BoundedVec};
use sp_runtime::DispatchError;

const H: ContentHash = [7u8; 32];

fn signed(who: u64) -> RuntimeOrigin {
	RuntimeOrigin::signed(who)
}

/// Patient self-registers; doctor, insurer and admin get roles from root.
fn setup_roles() {
	assert_ok!(Healthcare::register_patient(signed(PATIENT), H));
	assert_ok!(Healthcare::assign_role(RuntimeOrigin::root(), DOCTOR, Role::Doctor, H));
	assert_ok!(Healthcare::assign_role(RuntimeOrigin::root(), INSURER, Role::Insurer, H));
	assert_ok!(Healthcare::assign_role(RuntimeOrigin::root(), ADMIN, Role::HospitalAdmin, H));
}

fn text(s: &str) -> AssetText {
	s.as_bytes().to_vec().try_into().unwrap()
}

fn bytes<S: frame_support::traits::Get<u32>>(n: usize) -> BoundedVec<u8, S> {
	vec![1u8; n].try_into().unwrap()
}

// ---------- Profiles and roles ----------

#[test]
fn patient_can_self_register_once() {
	new_test_ext().execute_with(|| {
		assert_ok!(Healthcare::register_patient(signed(PATIENT), H));
		assert_eq!(Profiles::<Test>::get(PATIENT).unwrap().role, Role::Patient);
		System::assert_last_event(Event::PatientRegistered { who: PATIENT }.into());
		assert_noop!(
			Healthcare::register_patient(signed(PATIENT), H),
			Error::<Test>::AlreadyRegistered
		);
	});
}

#[test]
fn only_admin_origin_can_assign_roles() {
	new_test_ext().execute_with(|| {
		assert_noop!(
			Healthcare::assign_role(signed(OTHER), OTHER, Role::Doctor, H),
			DispatchError::BadOrigin
		);
		assert_ok!(Healthcare::assign_role(RuntimeOrigin::root(), OTHER, Role::Doctor, H));
		assert_eq!(Profiles::<Test>::get(OTHER).unwrap().role, Role::Doctor);
	});
}

#[test]
fn update_and_deregister_profile() {
	new_test_ext().execute_with(|| {
		assert_noop!(Healthcare::update_profile(signed(PATIENT), H), Error::<Test>::NotRegistered);
		assert_ok!(Healthcare::register_patient(signed(PATIENT), H));
		assert_ok!(Healthcare::update_profile(signed(PATIENT), [9u8; 32]));
		assert_eq!(Profiles::<Test>::get(PATIENT).unwrap().profile_hash, [9u8; 32]);
		assert_ok!(Healthcare::deregister(signed(PATIENT)));
		assert!(Profiles::<Test>::get(PATIENT).is_none());
		assert_noop!(Healthcare::deregister(signed(PATIENT)), Error::<Test>::NotRegistered);
	});
}

// ---------- Appointments ----------

#[test]
fn appointment_lifecycle() {
	new_test_ext().execute_with(|| {
		setup_roles();
		assert_ok!(Healthcare::schedule_appointment(signed(PATIENT), DOCTOR, H, 1_700_000_000));
		assert_eq!(Appointments::<Test>::get(0).unwrap().status, AppointmentStatus::Requested);

		// Only the requested doctor may decide.
		assert_noop!(
			Healthcare::approve_appointment(signed(ADMIN), 0),
			Error::<Test>::NotAuthorized
		);
		assert_ok!(Healthcare::approve_appointment(signed(DOCTOR), 0));
		assert_eq!(Appointments::<Test>::get(0).unwrap().status, AppointmentStatus::Approved);

		// A decided appointment cannot be decided again.
		assert_noop!(
			Healthcare::reject_appointment(signed(DOCTOR), 0),
			Error::<Test>::InvalidStatus
		);
	});
}

#[test]
fn appointment_requires_patient_and_doctor_roles() {
	new_test_ext().execute_with(|| {
		setup_roles();
		assert_noop!(
			Healthcare::schedule_appointment(signed(PATIENT), INSURER, H, 0),
			Error::<Test>::WrongRole
		);
		assert_noop!(
			Healthcare::schedule_appointment(signed(OTHER), DOCTOR, H, 0),
			Error::<Test>::NotRegistered
		);
	});
}

// ---------- Billing and insurance ----------

#[test]
fn bill_partial_then_full_payment_transfers_funds() {
	new_test_ext().execute_with(|| {
		setup_roles();
		assert_ok!(Healthcare::generate_bill(signed(DOCTOR), PATIENT, 1_000));
		assert_ok!(Healthcare::pay_bill(signed(PATIENT), 0, 400));
		assert_eq!(Balances::free_balance(PATIENT), INITIAL_BALANCE - 400);
		assert_eq!(Balances::free_balance(DOCTOR), INITIAL_BALANCE + 400);
		System::assert_last_event(
			Event::BillPaid { id: 0, payer: PATIENT, amount: 400, outstanding: 600 }.into(),
		);
		assert_noop!(Healthcare::pay_bill(signed(PATIENT), 0, 601), Error::<Test>::Overpayment);
		assert_ok!(Healthcare::pay_bill(signed(PATIENT), 0, 600));
		assert_eq!(Bills::<Test>::get(0).unwrap().paid, 1_000);
	});
}

#[test]
fn billing_access_rules() {
	new_test_ext().execute_with(|| {
		setup_roles();
		// Patients and insurers cannot issue bills.
		assert_noop!(
			Healthcare::generate_bill(signed(INSURER), PATIENT, 10),
			Error::<Test>::WrongRole
		);
		assert_noop!(Healthcare::generate_bill(signed(DOCTOR), PATIENT, 0), Error::<Test>::ZeroAmount);
		assert_ok!(Healthcare::generate_bill(signed(ADMIN), PATIENT, 10));
		// Only the billed patient pays.
		assert_noop!(Healthcare::pay_bill(signed(OTHER), 0, 5), Error::<Test>::NotAuthorized);
	});
}

#[test]
fn approved_claim_pays_issuer_from_insurer() {
	new_test_ext().execute_with(|| {
		setup_roles();
		assert_ok!(Healthcare::generate_bill(signed(DOCTOR), PATIENT, 1_000));
		assert_ok!(Healthcare::claim_insurance(signed(PATIENT), 0, INSURER, 700, H));
		assert_noop!(Healthcare::decide_claim(signed(DOCTOR), 0, true), Error::<Test>::NotAuthorized);
		assert_ok!(Healthcare::decide_claim(signed(INSURER), 0, true));
		assert_eq!(Balances::free_balance(INSURER), INITIAL_BALANCE - 700);
		assert_eq!(Balances::free_balance(DOCTOR), INITIAL_BALANCE + 700);
		assert_eq!(Bills::<Test>::get(0).unwrap().paid, 700);
		assert_eq!(Claims::<Test>::get(0).unwrap().status, ClaimStatus::Approved);
		assert_noop!(Healthcare::decide_claim(signed(INSURER), 0, false), Error::<Test>::InvalidStatus);
	});
}

#[test]
fn claim_cannot_exceed_outstanding_at_approval_time() {
	new_test_ext().execute_with(|| {
		setup_roles();
		assert_ok!(Healthcare::generate_bill(signed(DOCTOR), PATIENT, 1_000));
		assert_ok!(Healthcare::claim_insurance(signed(PATIENT), 0, INSURER, 700, H));
		// Patient pays most of the bill before the insurer decides.
		assert_ok!(Healthcare::pay_bill(signed(PATIENT), 0, 500));
		assert_noop!(Healthcare::decide_claim(signed(INSURER), 0, true), Error::<Test>::Overpayment);
		// Rejection is still possible and moves no funds.
		assert_ok!(Healthcare::decide_claim(signed(INSURER), 0, false));
		assert_eq!(Balances::free_balance(INSURER), INITIAL_BALANCE);
	});
}

// ---------- Assets ----------

#[test]
fn asset_lifecycle_and_ownership() {
	new_test_ext().execute_with(|| {
		setup_roles();
		assert_noop!(
			Healthcare::register_asset(signed(PATIENT), text("MRI"), 1, text("Ward 1"), AssetStatus::Available),
			Error::<Test>::WrongRole
		);
		assert_ok!(Healthcare::register_asset(
			signed(ADMIN),
			text("MRI"),
			1,
			text("Ward 1"),
			AssetStatus::Available
		));
		assert_noop!(
			Healthcare::update_asset(signed(DOCTOR), 0, 2, text("Ward 2"), AssetStatus::InUse),
			Error::<Test>::NotAuthorized
		);
		assert_ok!(Healthcare::update_asset(signed(ADMIN), 0, 2, text("Ward 2"), AssetStatus::InUse));
		let asset = Assets::<Test>::get(0).unwrap();
		assert_eq!((asset.quantity, asset.status), (2, AssetStatus::InUse));
		assert_ok!(Healthcare::remove_asset(signed(ADMIN), 0));
		assert!(Assets::<Test>::get(0).is_none());
	});
}

// ---------- Records, consent and access ----------

#[test]
fn doctor_needs_consent_to_add_records() {
	new_test_ext().execute_with(|| {
		setup_roles();
		assert_noop!(
			Healthcare::add_record_onchain(signed(DOCTOR), PATIENT, H, bytes(16)),
			Error::<Test>::NoConsent
		);
		assert_ok!(Healthcare::grant_consent(signed(PATIENT), DOCTOR));
		assert_ok!(Healthcare::add_record_onchain(signed(DOCTOR), PATIENT, H, bytes(16)));
		assert_eq!(Records::<Test>::get(0).unwrap().author, DOCTOR);

		assert_ok!(Healthcare::revoke_consent(signed(PATIENT), DOCTOR));
		assert_noop!(
			Healthcare::add_record_offchain(signed(DOCTOR), PATIENT, H, bytes(32)),
			Error::<Test>::NoConsent
		);
	});
}

#[test]
fn non_doctor_cannot_write_for_patient_even_with_wrong_consent() {
	new_test_ext().execute_with(|| {
		setup_roles();
		assert_noop!(Healthcare::grant_consent(signed(PATIENT), INSURER), Error::<Test>::WrongRole);
		assert_noop!(
			Healthcare::add_record_onchain(signed(INSURER), PATIENT, H, bytes(16)),
			Error::<Test>::WrongRole
		);
	});
}

#[test]
fn storage_modes_write_to_separate_maps() {
	new_test_ext().execute_with(|| {
		setup_roles();
		assert_ok!(Healthcare::add_record_onchain(signed(PATIENT), PATIENT, H, bytes(512)));
		assert_ok!(Healthcare::add_record_offchain(signed(PATIENT), PATIENT, H, bytes(46)));
		assert_eq!(Records::<Test>::get(0).unwrap().storage, RecordStorage::OnChain);
		assert_eq!(RecordCiphertext::<Test>::get(0).unwrap().len(), 512);
		assert!(RecordLocator::<Test>::get(0).is_none());
		assert_eq!(Records::<Test>::get(1).unwrap().storage, RecordStorage::OffChain);
		assert_eq!(RecordLocator::<Test>::get(1).unwrap().len(), 46);
		assert!(RecordCiphertext::<Test>::get(1).is_none());
	});
}

#[test]
fn access_grants_are_owner_only_and_bounded() {
	new_test_ext().execute_with(|| {
		setup_roles();
		assert_ok!(Healthcare::add_record_offchain(signed(PATIENT), PATIENT, H, bytes(46)));
		assert_noop!(
			Healthcare::grant_access(signed(DOCTOR), 0, DOCTOR, bytes(48)),
			Error::<Test>::NotAuthorized
		);
		for grantee in 100..108u64 {
			assert_ok!(Healthcare::grant_access(signed(PATIENT), 0, grantee, bytes(48)));
		}
		assert_eq!(GrantCount::<Test>::get(0), 8);
		// Re-granting an existing grantee replaces the key and does not count again.
		assert_ok!(Healthcare::grant_access(signed(PATIENT), 0, 100, bytes(48)));
		assert_noop!(
			Healthcare::grant_access(signed(PATIENT), 0, 200, bytes(48)),
			Error::<Test>::TooManyGrants
		);
		assert_ok!(Healthcare::revoke_access(signed(PATIENT), 0, 100));
		assert_eq!(GrantCount::<Test>::get(0), 7);
		assert!(AccessGrants::<Test>::get(0, 100).is_none());
	});
}

#[test]
fn erase_removes_record_and_grants_from_state() {
	new_test_ext().execute_with(|| {
		setup_roles();
		assert_ok!(Healthcare::add_record_onchain(signed(PATIENT), PATIENT, H, bytes(64)));
		assert_ok!(Healthcare::grant_access(signed(PATIENT), 0, DOCTOR, bytes(48)));
		assert_ok!(Healthcare::grant_access(signed(PATIENT), 0, INSURER, bytes(48)));
		assert_noop!(Healthcare::erase_record(signed(DOCTOR), 0), Error::<Test>::NotAuthorized);
		assert_ok!(Healthcare::erase_record(signed(PATIENT), 0));
		assert!(Records::<Test>::get(0).is_none());
		assert!(RecordCiphertext::<Test>::get(0).is_none());
		assert!(AccessGrants::<Test>::get(0, DOCTOR).is_none());
		assert!(AccessGrants::<Test>::get(0, INSURER).is_none());
		assert_eq!(GrantCount::<Test>::get(0), 0);
		System::assert_last_event(Event::RecordErased { id: 0 }.into());
	});
}

#[test]
fn oversized_payloads_are_rejected_by_bounds() {
	new_test_ext().execute_with(|| {
		let too_big: Result<BoundedVec<u8, <Test as Config>::MaxRecordLen>, _> =
			vec![0u8; 1025].try_into();
		assert!(too_big.is_err());
	});
}
