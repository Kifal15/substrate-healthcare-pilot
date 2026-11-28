//! # Healthcare Pallet
//!
//! Runtime logic for the healthcare data management prototype evaluated in the paper
//! "Performance Evaluation of Substrate Blockchain Framework for Healthcare Data Management
//! Applications".
//!
//! ## Overview
//!
//! - **Role-based access control (RBAC).** Every participant has a [`Profile`] holding a
//!   [`Role`]. Anyone may self-register as a [`Role::Patient`]; privileged roles (doctor, insurer,
//!   hospital admin) can only be assigned by [`Config::AdminOrigin`].
//! - **Personal data stays off-chain.** A profile stores only a 32-byte commitment (hash) to the
//!   participant's personal details, never the details themselves.
//! - **Appointments, billing, insurance claims and asset management.**
//! - **Medical records** in one of two storage modes, so both can be measured on the same chain:
//!   - [`RecordStorage::OnChain`]: the encrypted record (ciphertext) is written to chain state.
//!   - [`RecordStorage::OffChain`]: only the content hash and a locator are written on-chain; the
//!     encrypted record lives in external storage.
//!
//!   All encryption happens client-side. The chain never sees plaintext or an unwrapped key; per
//!   grantee it stores only a *wrapped* key (the record key encrypted to the grantee's public
//!   key). The patient grants and revokes access, and can erase a record from chain state.
//!
//! Note that erasing a record removes it from the current state only. The extrinsic that created
//! an on-chain record (including its ciphertext) remains in historical block bodies on any node
//! that keeps them. That is the main privacy difference between the two storage modes.

#![cfg_attr(not(feature = "std"), no_std)]

extern crate alloc;

pub use pallet::*;

#[cfg(test)]
mod mock;

#[cfg(test)]
mod tests;

#[cfg(feature = "runtime-benchmarks")]
mod benchmarking;
pub mod weights;
pub use weights::*;

#[frame_support::pallet]
pub mod pallet {
	use super::*;
	use codec::DecodeWithMemTracking;
	use frame_support::{
		pallet_prelude::*,
		traits::{
			fungible::{Inspect, Mutate},
			tokens::Preservation,
		},
	};
	use frame_system::pallet_prelude::*;
	use sp_runtime::traits::{Saturating, Zero};

	/// Balance type of the configured currency.
	pub type BalanceOf<T> =
		<<T as Config>::Currency as Inspect<<T as frame_system::Config>::AccountId>>::Balance;

	/// A 32-byte hash (e.g. BLAKE2-256 or SHA-256) computed off-chain by the client.
	pub type ContentHash = [u8; 32];

	pub type AppointmentId = u64;
	pub type BillId = u64;
	pub type ClaimId = u64;
	pub type AssetId = u64;
	pub type RecordId = u64;

	/// Maximum length of an asset name or location, in bytes.
	pub const MAX_ASSET_TEXT_LEN: u32 = 64;
	pub type AssetText = BoundedVec<u8, ConstU32<MAX_ASSET_TEXT_LEN>>;

	#[derive(
		Encode,
		Decode,
		DecodeWithMemTracking,
		MaxEncodedLen,
		TypeInfo,
		Clone,
		Copy,
		PartialEq,
		Eq,
		RuntimeDebug,
	)]
	pub enum Role {
		Patient,
		Doctor,
		Insurer,
		HospitalAdmin,
	}

	#[derive(Encode, Decode, MaxEncodedLen, TypeInfo, Clone, PartialEq, Eq, RuntimeDebug)]
	pub struct Profile {
		pub role: Role,
		/// Commitment to the participant's off-chain personal details.
		pub profile_hash: ContentHash,
	}

	#[derive(Encode, Decode, MaxEncodedLen, TypeInfo, Clone, Copy, PartialEq, Eq, RuntimeDebug)]
	pub enum AppointmentStatus {
		Requested,
		Approved,
		Rejected,
	}

	#[derive(Encode, Decode, MaxEncodedLen, TypeInfo, Clone, PartialEq, Eq, RuntimeDebug)]
	pub struct Appointment<AccountId> {
		pub patient: AccountId,
		pub doctor: AccountId,
		/// Hash of the (off-chain) reason for the appointment.
		pub reason_hash: ContentHash,
		/// Requested time slot as a Unix timestamp in seconds.
		pub time_slot: u64,
		pub status: AppointmentStatus,
	}

	#[derive(Encode, Decode, MaxEncodedLen, TypeInfo, Clone, PartialEq, Eq, RuntimeDebug)]
	pub struct Bill<AccountId, Balance> {
		pub patient: AccountId,
		/// The doctor or hospital admin who issued the bill and receives payment.
		pub issuer: AccountId,
		pub amount: Balance,
		pub paid: Balance,
	}

	#[derive(Encode, Decode, MaxEncodedLen, TypeInfo, Clone, Copy, PartialEq, Eq, RuntimeDebug)]
	pub enum ClaimStatus {
		Pending,
		Approved,
		Rejected,
	}

	#[derive(Encode, Decode, MaxEncodedLen, TypeInfo, Clone, PartialEq, Eq, RuntimeDebug)]
	pub struct Claim<AccountId, Balance> {
		pub bill_id: BillId,
		pub patient: AccountId,
		pub insurer: AccountId,
		pub amount: Balance,
		/// Hash of the (off-chain) claim justification.
		pub reason_hash: ContentHash,
		pub status: ClaimStatus,
	}

	#[derive(
		Encode,
		Decode,
		DecodeWithMemTracking,
		MaxEncodedLen,
		TypeInfo,
		Clone,
		Copy,
		PartialEq,
		Eq,
		RuntimeDebug,
	)]
	pub enum AssetStatus {
		Available,
		InUse,
		Maintenance,
		Retired,
	}

	#[derive(Encode, Decode, MaxEncodedLen, TypeInfo, Clone, PartialEq, Eq, RuntimeDebug)]
	pub struct Asset<AccountId> {
		pub owner: AccountId,
		pub name: AssetText,
		pub quantity: u32,
		pub location: AssetText,
		pub status: AssetStatus,
	}

	#[derive(
		Encode,
		Decode,
		DecodeWithMemTracking,
		MaxEncodedLen,
		TypeInfo,
		Clone,
		Copy,
		PartialEq,
		Eq,
		RuntimeDebug,
	)]
	pub enum RecordStorage {
		/// Ciphertext is stored in chain state ([`RecordCiphertext`]).
		OnChain,
		/// Only a locator is stored on-chain ([`RecordLocator`]); ciphertext is held externally.
		OffChain,
	}

	#[derive(Encode, Decode, MaxEncodedLen, TypeInfo, Clone, PartialEq, Eq, RuntimeDebug)]
	pub struct RecordMeta<AccountId, BlockNumber> {
		pub patient: AccountId,
		pub author: AccountId,
		/// Hash of the ciphertext, so any holder can verify the record has not been altered.
		pub content_hash: ContentHash,
		pub storage: RecordStorage,
		pub created_at: BlockNumber,
	}

	#[pallet::pallet]
	pub struct Pallet<T>(_);

	#[pallet::config]
	pub trait Config: frame_system::Config {
		/// The overarching runtime event type.
		type RuntimeEvent: From<Event<Self>> + IsType<<Self as frame_system::Config>::RuntimeEvent>;
		/// Currency used to pay bills and settle insurance claims.
		type Currency: Mutate<Self::AccountId>;
		/// Origin allowed to assign privileged roles.
		type AdminOrigin: EnsureOrigin<Self::RuntimeOrigin>;
		/// Maximum size of an on-chain record ciphertext, in bytes.
		#[pallet::constant]
		type MaxRecordLen: Get<u32>;
		/// Maximum size of an off-chain record locator (e.g. a URI or CID), in bytes.
		#[pallet::constant]
		type MaxLocatorLen: Get<u32>;
		/// Maximum size of a wrapped record key, in bytes.
		#[pallet::constant]
		type MaxWrappedKeyLen: Get<u32>;
		/// Maximum number of access grants per record.
		#[pallet::constant]
		type MaxGrantsPerRecord: Get<u32>;
		/// Weight information for the extrinsics in this pallet.
		type WeightInfo: WeightInfo;
	}

	#[pallet::storage]
	pub type Profiles<T: Config> = StorageMap<_, Blake2_128Concat, T::AccountId, Profile>;

	#[pallet::storage]
	pub type NextAppointmentId<T> = StorageValue<_, AppointmentId, ValueQuery>;

	#[pallet::storage]
	pub type Appointments<T: Config> =
		StorageMap<_, Blake2_128Concat, AppointmentId, Appointment<T::AccountId>>;

	#[pallet::storage]
	pub type NextBillId<T> = StorageValue<_, BillId, ValueQuery>;

	#[pallet::storage]
	pub type Bills<T: Config> =
		StorageMap<_, Blake2_128Concat, BillId, Bill<T::AccountId, BalanceOf<T>>>;

	#[pallet::storage]
	pub type NextClaimId<T> = StorageValue<_, ClaimId, ValueQuery>;

	#[pallet::storage]
	pub type Claims<T: Config> =
		StorageMap<_, Blake2_128Concat, ClaimId, Claim<T::AccountId, BalanceOf<T>>>;

	#[pallet::storage]
	pub type NextAssetId<T> = StorageValue<_, AssetId, ValueQuery>;

	#[pallet::storage]
	pub type Assets<T: Config> = StorageMap<_, Blake2_128Concat, AssetId, Asset<T::AccountId>>;

	/// Patients' consent for a doctor to add records on their behalf: (patient, doctor) -> ().
	#[pallet::storage]
	pub type Consents<T: Config> = StorageDoubleMap<
		_,
		Blake2_128Concat,
		T::AccountId,
		Blake2_128Concat,
		T::AccountId,
		(),
	>;

	#[pallet::storage]
	pub type NextRecordId<T> = StorageValue<_, RecordId, ValueQuery>;

	#[pallet::storage]
	pub type Records<T: Config> =
		StorageMap<_, Blake2_128Concat, RecordId, RecordMeta<T::AccountId, BlockNumberFor<T>>>;

	#[pallet::storage]
	pub type RecordCiphertext<T: Config> =
		StorageMap<_, Blake2_128Concat, RecordId, BoundedVec<u8, T::MaxRecordLen>>;

	#[pallet::storage]
	pub type RecordLocator<T: Config> =
		StorageMap<_, Blake2_128Concat, RecordId, BoundedVec<u8, T::MaxLocatorLen>>;

	/// Wrapped record keys: (record, grantee) -> record key encrypted to the grantee.
	#[pallet::storage]
	pub type AccessGrants<T: Config> = StorageDoubleMap<
		_,
		Blake2_128Concat,
		RecordId,
		Blake2_128Concat,
		T::AccountId,
		BoundedVec<u8, T::MaxWrappedKeyLen>,
	>;

	#[pallet::storage]
	pub type GrantCount<T> = StorageMap<_, Blake2_128Concat, RecordId, u32, ValueQuery>;

	#[pallet::event]
	#[pallet::generate_deposit(pub(super) fn deposit_event)]
	pub enum Event<T: Config> {
		PatientRegistered { who: T::AccountId },
		RoleAssigned { who: T::AccountId, role: Role },
		ProfileUpdated { who: T::AccountId },
		Deregistered { who: T::AccountId },
		AppointmentScheduled { id: AppointmentId, patient: T::AccountId, doctor: T::AccountId },
		AppointmentApproved { id: AppointmentId },
		AppointmentRejected { id: AppointmentId },
		BillGenerated { id: BillId, patient: T::AccountId, issuer: T::AccountId, amount: BalanceOf<T> },
		BillPaid { id: BillId, payer: T::AccountId, amount: BalanceOf<T>, outstanding: BalanceOf<T> },
		ClaimSubmitted { id: ClaimId, bill_id: BillId, insurer: T::AccountId, amount: BalanceOf<T> },
		ClaimDecided { id: ClaimId, approved: bool },
		AssetRegistered { id: AssetId, owner: T::AccountId },
		AssetUpdated { id: AssetId },
		AssetRemoved { id: AssetId },
		ConsentGranted { patient: T::AccountId, doctor: T::AccountId },
		ConsentRevoked { patient: T::AccountId, doctor: T::AccountId },
		RecordAdded {
			id: RecordId,
			patient: T::AccountId,
			author: T::AccountId,
			storage: RecordStorage,
			content_hash: ContentHash,
		},
		AccessGranted { record_id: RecordId, grantee: T::AccountId },
		AccessRevoked { record_id: RecordId, grantee: T::AccountId },
		RecordErased { id: RecordId },
	}

	#[pallet::error]
	pub enum Error<T> {
		/// The account already has a profile.
		AlreadyRegistered,
		/// The account has no profile.
		NotRegistered,
		/// The account does not hold the role required for this action.
		WrongRole,
		/// The caller is not the party allowed to perform this action.
		NotAuthorized,
		AppointmentNotFound,
		BillNotFound,
		ClaimNotFound,
		AssetNotFound,
		RecordNotFound,
		/// The item is not in a state that allows this action.
		InvalidStatus,
		/// The amount must be greater than zero.
		ZeroAmount,
		/// The amount exceeds what is still owed on the bill.
		Overpayment,
		/// The patient has not given this doctor consent to add records.
		NoConsent,
		/// The record already has the maximum number of access grants.
		TooManyGrants,
		/// An identifier counter overflowed.
		IdOverflow,
	}

	#[pallet::call]
	impl<T: Config> Pallet<T> {
		/// Register the caller as a patient.
		#[pallet::call_index(0)]
		#[pallet::weight(T::WeightInfo::register_patient())]
		pub fn register_patient(origin: OriginFor<T>, profile_hash: ContentHash) -> DispatchResult {
			let who = ensure_signed(origin)?;
			ensure!(!Profiles::<T>::contains_key(&who), Error::<T>::AlreadyRegistered);
			Profiles::<T>::insert(&who, Profile { role: Role::Patient, profile_hash });
			Self::deposit_event(Event::PatientRegistered { who });
			Ok(())
		}

		/// Assign any role to an account, creating or overwriting its profile.
		#[pallet::call_index(1)]
		#[pallet::weight(T::WeightInfo::assign_role())]
		pub fn assign_role(
			origin: OriginFor<T>,
			who: T::AccountId,
			role: Role,
			profile_hash: ContentHash,
		) -> DispatchResult {
			T::AdminOrigin::ensure_origin(origin)?;
			Profiles::<T>::insert(&who, Profile { role, profile_hash });
			Self::deposit_event(Event::RoleAssigned { who, role });
			Ok(())
		}

		/// Replace the caller's profile commitment (e.g. after rectifying personal details).
		#[pallet::call_index(2)]
		#[pallet::weight(T::WeightInfo::update_profile())]
		pub fn update_profile(origin: OriginFor<T>, profile_hash: ContentHash) -> DispatchResult {
			let who = ensure_signed(origin)?;
			Profiles::<T>::try_mutate(&who, |p| -> DispatchResult {
				let p = p.as_mut().ok_or(Error::<T>::NotRegistered)?;
				p.profile_hash = profile_hash;
				Ok(())
			})?;
			Self::deposit_event(Event::ProfileUpdated { who });
			Ok(())
		}

		/// Remove the caller's profile from chain state.
		#[pallet::call_index(3)]
		#[pallet::weight(T::WeightInfo::deregister())]
		pub fn deregister(origin: OriginFor<T>) -> DispatchResult {
			let who = ensure_signed(origin)?;
			ensure!(Profiles::<T>::contains_key(&who), Error::<T>::NotRegistered);
			Profiles::<T>::remove(&who);
			Self::deposit_event(Event::Deregistered { who });
			Ok(())
		}

		/// Request an appointment with a doctor.
		#[pallet::call_index(4)]
		#[pallet::weight(T::WeightInfo::schedule_appointment())]
		pub fn schedule_appointment(
			origin: OriginFor<T>,
			doctor: T::AccountId,
			reason_hash: ContentHash,
			time_slot: u64,
		) -> DispatchResult {
			let patient = ensure_signed(origin)?;
			Self::ensure_role(&patient, Role::Patient)?;
			Self::ensure_role(&doctor, Role::Doctor)?;
			let id = NextAppointmentId::<T>::try_mutate(Self::bump)?;
			Appointments::<T>::insert(
				id,
				Appointment {
					patient: patient.clone(),
					doctor: doctor.clone(),
					reason_hash,
					time_slot,
					status: AppointmentStatus::Requested,
				},
			);
			Self::deposit_event(Event::AppointmentScheduled { id, patient, doctor });
			Ok(())
		}

		/// Approve an appointment. Only the requested doctor may do this.
		#[pallet::call_index(5)]
		#[pallet::weight(T::WeightInfo::approve_appointment())]
		pub fn approve_appointment(origin: OriginFor<T>, id: AppointmentId) -> DispatchResult {
			let who = ensure_signed(origin)?;
			Self::decide_appointment(&who, id, AppointmentStatus::Approved)?;
			Self::deposit_event(Event::AppointmentApproved { id });
			Ok(())
		}

		/// Reject an appointment. Only the requested doctor may do this.
		#[pallet::call_index(6)]
		#[pallet::weight(T::WeightInfo::reject_appointment())]
		pub fn reject_appointment(origin: OriginFor<T>, id: AppointmentId) -> DispatchResult {
			let who = ensure_signed(origin)?;
			Self::decide_appointment(&who, id, AppointmentStatus::Rejected)?;
			Self::deposit_event(Event::AppointmentRejected { id });
			Ok(())
		}

		/// Bill a patient. Only doctors and hospital admins may issue bills.
		#[pallet::call_index(7)]
		#[pallet::weight(T::WeightInfo::generate_bill())]
		pub fn generate_bill(
			origin: OriginFor<T>,
			patient: T::AccountId,
			#[pallet::compact] amount: BalanceOf<T>,
		) -> DispatchResult {
			let issuer = ensure_signed(origin)?;
			Self::ensure_staff(&issuer)?;
			Self::ensure_role(&patient, Role::Patient)?;
			ensure!(!amount.is_zero(), Error::<T>::ZeroAmount);
			let id = NextBillId::<T>::try_mutate(Self::bump)?;
			Bills::<T>::insert(
				id,
				Bill { patient: patient.clone(), issuer: issuer.clone(), amount, paid: Zero::zero() },
			);
			Self::deposit_event(Event::BillGenerated { id, patient, issuer, amount });
			Ok(())
		}

		/// Pay all or part of a bill. Funds are transferred from the patient to the issuer.
		#[pallet::call_index(8)]
		#[pallet::weight(T::WeightInfo::pay_bill())]
		pub fn pay_bill(
			origin: OriginFor<T>,
			bill_id: BillId,
			#[pallet::compact] amount: BalanceOf<T>,
		) -> DispatchResult {
			let payer = ensure_signed(origin)?;
			ensure!(!amount.is_zero(), Error::<T>::ZeroAmount);
			let outstanding = Bills::<T>::try_mutate(bill_id, |b| -> Result<_, DispatchError> {
				let bill = b.as_mut().ok_or(Error::<T>::BillNotFound)?;
				ensure!(bill.patient == payer, Error::<T>::NotAuthorized);
				let outstanding = bill.amount.saturating_sub(bill.paid);
				ensure!(amount <= outstanding, Error::<T>::Overpayment);
				T::Currency::transfer(&payer, &bill.issuer, amount, Preservation::Preserve)?;
				bill.paid = bill.paid.saturating_add(amount);
				Ok(outstanding.saturating_sub(amount))
			})?;
			Self::deposit_event(Event::BillPaid { id: bill_id, payer, amount, outstanding });
			Ok(())
		}

		/// Ask an insurer to cover part of a bill.
		#[pallet::call_index(9)]
		#[pallet::weight(T::WeightInfo::claim_insurance())]
		pub fn claim_insurance(
			origin: OriginFor<T>,
			bill_id: BillId,
			insurer: T::AccountId,
			#[pallet::compact] amount: BalanceOf<T>,
			reason_hash: ContentHash,
		) -> DispatchResult {
			let patient = ensure_signed(origin)?;
			Self::ensure_role(&insurer, Role::Insurer)?;
			ensure!(!amount.is_zero(), Error::<T>::ZeroAmount);
			let bill = Bills::<T>::get(bill_id).ok_or(Error::<T>::BillNotFound)?;
			ensure!(bill.patient == patient, Error::<T>::NotAuthorized);
			ensure!(amount <= bill.amount.saturating_sub(bill.paid), Error::<T>::Overpayment);
			let id = NextClaimId::<T>::try_mutate(Self::bump)?;
			Claims::<T>::insert(
				id,
				Claim {
					bill_id,
					patient,
					insurer: insurer.clone(),
					amount,
					reason_hash,
					status: ClaimStatus::Pending,
				},
			);
			Self::deposit_event(Event::ClaimSubmitted { id, bill_id, insurer, amount });
			Ok(())
		}

		/// Approve or reject a pending claim. Approval pays the bill issuer from the insurer.
		#[pallet::call_index(10)]
		#[pallet::weight(T::WeightInfo::decide_claim())]
		pub fn decide_claim(origin: OriginFor<T>, claim_id: ClaimId, approve: bool) -> DispatchResult {
			let who = ensure_signed(origin)?;
			Claims::<T>::try_mutate(claim_id, |c| -> DispatchResult {
				let claim = c.as_mut().ok_or(Error::<T>::ClaimNotFound)?;
				ensure!(claim.insurer == who, Error::<T>::NotAuthorized);
				ensure!(claim.status == ClaimStatus::Pending, Error::<T>::InvalidStatus);
				if approve {
					Bills::<T>::try_mutate(claim.bill_id, |b| -> DispatchResult {
						let bill = b.as_mut().ok_or(Error::<T>::BillNotFound)?;
						// The bill may have been partly paid since the claim was submitted.
						ensure!(
							claim.amount <= bill.amount.saturating_sub(bill.paid),
							Error::<T>::Overpayment
						);
						T::Currency::transfer(&who, &bill.issuer, claim.amount, Preservation::Preserve)?;
						bill.paid = bill.paid.saturating_add(claim.amount);
						Ok(())
					})?;
					claim.status = ClaimStatus::Approved;
				} else {
					claim.status = ClaimStatus::Rejected;
				}
				Ok(())
			})?;
			Self::deposit_event(Event::ClaimDecided { id: claim_id, approved: approve });
			Ok(())
		}

		/// Register a medical asset. Only doctors and hospital admins may do this.
		#[pallet::call_index(11)]
		#[pallet::weight(T::WeightInfo::register_asset())]
		pub fn register_asset(
			origin: OriginFor<T>,
			name: AssetText,
			quantity: u32,
			location: AssetText,
			status: AssetStatus,
		) -> DispatchResult {
			let owner = ensure_signed(origin)?;
			Self::ensure_staff(&owner)?;
			let id = NextAssetId::<T>::try_mutate(Self::bump)?;
			Assets::<T>::insert(id, Asset { owner: owner.clone(), name, quantity, location, status });
			Self::deposit_event(Event::AssetRegistered { id, owner });
			Ok(())
		}

		/// Update an asset's quantity, location and status. Only its owner may do this.
		#[pallet::call_index(12)]
		#[pallet::weight(T::WeightInfo::update_asset())]
		pub fn update_asset(
			origin: OriginFor<T>,
			id: AssetId,
			quantity: u32,
			location: AssetText,
			status: AssetStatus,
		) -> DispatchResult {
			let who = ensure_signed(origin)?;
			Assets::<T>::try_mutate(id, |a| -> DispatchResult {
				let asset = a.as_mut().ok_or(Error::<T>::AssetNotFound)?;
				ensure!(asset.owner == who, Error::<T>::NotAuthorized);
				asset.quantity = quantity;
				asset.location = location;
				asset.status = status;
				Ok(())
			})?;
			Self::deposit_event(Event::AssetUpdated { id });
			Ok(())
		}

		/// Remove an asset from chain state. Only its owner may do this.
		#[pallet::call_index(13)]
		#[pallet::weight(T::WeightInfo::remove_asset())]
		pub fn remove_asset(origin: OriginFor<T>, id: AssetId) -> DispatchResult {
			let who = ensure_signed(origin)?;
			let asset = Assets::<T>::get(id).ok_or(Error::<T>::AssetNotFound)?;
			ensure!(asset.owner == who, Error::<T>::NotAuthorized);
			Assets::<T>::remove(id);
			Self::deposit_event(Event::AssetRemoved { id });
			Ok(())
		}

		/// Allow a doctor to add medical records for the calling patient.
		#[pallet::call_index(14)]
		#[pallet::weight(T::WeightInfo::grant_consent())]
		pub fn grant_consent(origin: OriginFor<T>, doctor: T::AccountId) -> DispatchResult {
			let patient = ensure_signed(origin)?;
			Self::ensure_role(&patient, Role::Patient)?;
			Self::ensure_role(&doctor, Role::Doctor)?;
			Consents::<T>::insert(&patient, &doctor, ());
			Self::deposit_event(Event::ConsentGranted { patient, doctor });
			Ok(())
		}

		/// Withdraw a doctor's consent to add records.
		#[pallet::call_index(15)]
		#[pallet::weight(T::WeightInfo::revoke_consent())]
		pub fn revoke_consent(origin: OriginFor<T>, doctor: T::AccountId) -> DispatchResult {
			let patient = ensure_signed(origin)?;
			ensure!(Consents::<T>::contains_key(&patient, &doctor), Error::<T>::NoConsent);
			Consents::<T>::remove(&patient, &doctor);
			Self::deposit_event(Event::ConsentRevoked { patient, doctor });
			Ok(())
		}

		/// Add a medical record whose ciphertext is stored in chain state.
		#[pallet::call_index(16)]
		#[pallet::weight(T::WeightInfo::add_record_onchain(ciphertext.len() as u32))]
		pub fn add_record_onchain(
			origin: OriginFor<T>,
			patient: T::AccountId,
			content_hash: ContentHash,
			ciphertext: BoundedVec<u8, T::MaxRecordLen>,
		) -> DispatchResult {
			let author = ensure_signed(origin)?;
			let id = Self::insert_record(&author, &patient, content_hash, RecordStorage::OnChain)?;
			RecordCiphertext::<T>::insert(id, ciphertext);
			Ok(())
		}

		/// Add a medical record whose ciphertext is held off-chain at `locator`.
		#[pallet::call_index(17)]
		#[pallet::weight(T::WeightInfo::add_record_offchain(locator.len() as u32))]
		pub fn add_record_offchain(
			origin: OriginFor<T>,
			patient: T::AccountId,
			content_hash: ContentHash,
			locator: BoundedVec<u8, T::MaxLocatorLen>,
		) -> DispatchResult {
			let author = ensure_signed(origin)?;
			let id = Self::insert_record(&author, &patient, content_hash, RecordStorage::OffChain)?;
			RecordLocator::<T>::insert(id, locator);
			Ok(())
		}

		/// Give `grantee` access to a record by publishing the record key wrapped to them.
		/// Calling it again for the same grantee replaces the wrapped key.
		#[pallet::call_index(18)]
		#[pallet::weight(T::WeightInfo::grant_access())]
		pub fn grant_access(
			origin: OriginFor<T>,
			record_id: RecordId,
			grantee: T::AccountId,
			wrapped_key: BoundedVec<u8, T::MaxWrappedKeyLen>,
		) -> DispatchResult {
			let who = ensure_signed(origin)?;
			Self::ensure_record_owner(&who, record_id)?;
			if !AccessGrants::<T>::contains_key(record_id, &grantee) {
				GrantCount::<T>::try_mutate(record_id, |n| -> DispatchResult {
					ensure!(*n < T::MaxGrantsPerRecord::get(), Error::<T>::TooManyGrants);
					*n += 1;
					Ok(())
				})?;
			}
			AccessGrants::<T>::insert(record_id, &grantee, wrapped_key);
			Self::deposit_event(Event::AccessGranted { record_id, grantee });
			Ok(())
		}

		/// Remove a grantee's wrapped key. The client should also re-encrypt the record under a
		/// new key if the grantee may already hold the old one.
		#[pallet::call_index(19)]
		#[pallet::weight(T::WeightInfo::revoke_access())]
		pub fn revoke_access(
			origin: OriginFor<T>,
			record_id: RecordId,
			grantee: T::AccountId,
		) -> DispatchResult {
			let who = ensure_signed(origin)?;
			Self::ensure_record_owner(&who, record_id)?;
			ensure!(AccessGrants::<T>::contains_key(record_id, &grantee), Error::<T>::NotAuthorized);
			AccessGrants::<T>::remove(record_id, &grantee);
			GrantCount::<T>::mutate(record_id, |n| *n = n.saturating_sub(1));
			Self::deposit_event(Event::AccessRevoked { record_id, grantee });
			Ok(())
		}

		/// Erase a record and all its access grants from chain state. Only the patient may do
		/// this. Historical blocks are not altered.
		#[pallet::call_index(20)]
		#[pallet::weight(T::WeightInfo::erase_record(T::MaxGrantsPerRecord::get()))]
		pub fn erase_record(origin: OriginFor<T>, record_id: RecordId) -> DispatchResult {
			let who = ensure_signed(origin)?;
			Self::ensure_record_owner(&who, record_id)?;
			Records::<T>::remove(record_id);
			RecordCiphertext::<T>::remove(record_id);
			RecordLocator::<T>::remove(record_id);
			let _ = AccessGrants::<T>::clear_prefix(record_id, T::MaxGrantsPerRecord::get(), None);
			GrantCount::<T>::remove(record_id);
			Self::deposit_event(Event::RecordErased { id: record_id });
			Ok(())
		}
	}

	impl<T: Config> Pallet<T> {
		/// Return the current value of an id counter and advance it.
		fn bump(next: &mut u64) -> Result<u64, DispatchError> {
			let id = *next;
			*next = id.checked_add(1).ok_or(Error::<T>::IdOverflow)?;
			Ok(id)
		}

		fn ensure_role(who: &T::AccountId, role: Role) -> DispatchResult {
			let profile = Profiles::<T>::get(who).ok_or(Error::<T>::NotRegistered)?;
			ensure!(profile.role == role, Error::<T>::WrongRole);
			Ok(())
		}

		/// Doctors and hospital admins.
		fn ensure_staff(who: &T::AccountId) -> DispatchResult {
			let profile = Profiles::<T>::get(who).ok_or(Error::<T>::NotRegistered)?;
			ensure!(
				matches!(profile.role, Role::Doctor | Role::HospitalAdmin),
				Error::<T>::WrongRole
			);
			Ok(())
		}

		fn decide_appointment(
			who: &T::AccountId,
			id: AppointmentId,
			status: AppointmentStatus,
		) -> DispatchResult {
			Appointments::<T>::try_mutate(id, |a| -> DispatchResult {
				let appt = a.as_mut().ok_or(Error::<T>::AppointmentNotFound)?;
				ensure!(appt.doctor == *who, Error::<T>::NotAuthorized);
				ensure!(appt.status == AppointmentStatus::Requested, Error::<T>::InvalidStatus);
				appt.status = status;
				Ok(())
			})
		}

		fn ensure_record_owner(who: &T::AccountId, record_id: RecordId) -> DispatchResult {
			let meta = Records::<T>::get(record_id).ok_or(Error::<T>::RecordNotFound)?;
			ensure!(meta.patient == *who, Error::<T>::NotAuthorized);
			Ok(())
		}

		/// Check that `author` may write a record for `patient`, then store its metadata.
		/// A patient may always write their own records; a doctor needs the patient's consent.
		fn insert_record(
			author: &T::AccountId,
			patient: &T::AccountId,
			content_hash: ContentHash,
			storage: RecordStorage,
		) -> Result<RecordId, DispatchError> {
			Self::ensure_role(patient, Role::Patient)?;
			if author != patient {
				Self::ensure_role(author, Role::Doctor)?;
				ensure!(Consents::<T>::contains_key(patient, author), Error::<T>::NoConsent);
			}
			let id = NextRecordId::<T>::try_mutate(Self::bump)?;
			Records::<T>::insert(
				id,
				RecordMeta {
					patient: patient.clone(),
					author: author.clone(),
					content_hash,
					storage,
					created_at: frame_system::Pallet::<T>::block_number(),
				},
			);
			Self::deposit_event(Event::RecordAdded {
				id,
				patient: patient.clone(),
				author: author.clone(),
				storage,
				content_hash,
			});
			Ok(id)
		}
	}
}
