// Package main is the Hyperledger Fabric baseline for pallet-healthcare.
//
// It implements the operations used in the Substrate experiments with the same access rules:
//
//   - RegisterPatient: any client registers itself as a patient (profile = role + hash).
//   - AssignRole: only an organisation admin (OU=admin) may assign doctor/insurer/admin roles.
//   - AddRecordOnchain / AddRecordOffchain: the patient, or a doctor with the patient's consent,
//     stores an encrypted record (ciphertext in world state) or its hash and locator.
//   - GrantConsent / RevokeConsent, ScheduleAppointment, EraseRecord.
//
// Differences from the pallet, both idiomatic Fabric: identities are Fabric client IDs (X.509)
// instead of sr25519 accounts, and records and appointments are keyed by transaction ID instead
// of a shared counter, which would make concurrent transactions conflict under MVCC validation.
package main

import (
	"encoding/base64"
	"encoding/json"
	"fmt"

	"github.com/hyperledger/fabric-chaincode-go/v2/pkg/cid"
	"github.com/hyperledger/fabric-contract-api-go/v2/contractapi"
)

const (
	MaxRecordLen  = 64 * 1024
	MaxLocatorLen = 256
)

type Contract struct {
	contractapi.Contract
}

type Profile struct {
	Role        string `json:"role"`
	ProfileHash string `json:"profileHash"`
}

type RecordMeta struct {
	Patient     string `json:"patient"`
	Author      string `json:"author"`
	ContentHash string `json:"contentHash"`
	Storage     string `json:"storage"` // "OnChain" or "OffChain"
	TxID        string `json:"txId"`
}

type Appointment struct {
	Patient    string `json:"patient"`
	Doctor     string `json:"doctor"`
	ReasonHash string `json:"reasonHash"`
	TimeSlot   uint64 `json:"timeSlot"`
	Status     string `json:"status"`
}

func caller(ctx contractapi.TransactionContextInterface) (string, error) {
	return ctx.GetClientIdentity().GetID()
}

func profileKey(id string) string           { return "profile~" + id }
func consentKey(patient, doctor string) string { return "consent~" + patient + "~" + doctor }
func recordKey(id string) string            { return "record~" + id }
func ciphertextKey(id string) string        { return "ciphertext~" + id }
func locatorKey(id string) string           { return "locator~" + id }
func appointmentKey(id string) string       { return "appointment~" + id }

func getProfile(ctx contractapi.TransactionContextInterface, id string) (*Profile, error) {
	b, err := ctx.GetStub().GetState(profileKey(id))
	if err != nil {
		return nil, err
	}
	if b == nil {
		return nil, fmt.Errorf("NotRegistered")
	}
	var p Profile
	if err := json.Unmarshal(b, &p); err != nil {
		return nil, err
	}
	return &p, nil
}

func ensureRole(ctx contractapi.TransactionContextInterface, id, role string) error {
	p, err := getProfile(ctx, id)
	if err != nil {
		return err
	}
	if p.Role != role {
		return fmt.Errorf("WrongRole")
	}
	return nil
}

func putJSON(ctx contractapi.TransactionContextInterface, key string, v any) error {
	b, err := json.Marshal(v)
	if err != nil {
		return err
	}
	return ctx.GetStub().PutState(key, b)
}

// RegisterPatient registers the calling client as a patient.
func (c *Contract) RegisterPatient(ctx contractapi.TransactionContextInterface, profileHash string) error {
	me, err := caller(ctx)
	if err != nil {
		return err
	}
	if b, _ := ctx.GetStub().GetState(profileKey(me)); b != nil {
		return fmt.Errorf("AlreadyRegistered")
	}
	return putJSON(ctx, profileKey(me), Profile{Role: "Patient", ProfileHash: profileHash})
}

// AssignRole sets any role for a client ID. Only organisation admins may call it.
func (c *Contract) AssignRole(ctx contractapi.TransactionContextInterface, who, role, profileHash string) error {
	isAdmin, err := cid.HasOUValue(ctx.GetStub(), "admin")
	if err != nil {
		return err
	}
	if !isAdmin {
		return fmt.Errorf("BadOrigin")
	}
	switch role {
	case "Patient", "Doctor", "Insurer", "HospitalAdmin":
	default:
		return fmt.Errorf("UnknownRole")
	}
	return putJSON(ctx, profileKey(who), Profile{Role: role, ProfileHash: profileHash})
}

// MyID returns the calling client's ID, so clients can learn the ID other parties refer to.
func (c *Contract) MyID(ctx contractapi.TransactionContextInterface) (string, error) {
	return caller(ctx)
}

func (c *Contract) GrantConsent(ctx contractapi.TransactionContextInterface, doctor string) error {
	me, err := caller(ctx)
	if err != nil {
		return err
	}
	if err := ensureRole(ctx, me, "Patient"); err != nil {
		return err
	}
	if err := ensureRole(ctx, doctor, "Doctor"); err != nil {
		return err
	}
	return ctx.GetStub().PutState(consentKey(me, doctor), []byte{1})
}

func (c *Contract) RevokeConsent(ctx contractapi.TransactionContextInterface, doctor string) error {
	me, err := caller(ctx)
	if err != nil {
		return err
	}
	return ctx.GetStub().DelState(consentKey(me, doctor))
}

// insertRecord applies the pallet's write rule: a patient may always write their own records;
// a doctor needs the patient's consent.
func insertRecord(ctx contractapi.TransactionContextInterface, patient, contentHash, storage string) (string, error) {
	author, err := caller(ctx)
	if err != nil {
		return "", err
	}
	if err := ensureRole(ctx, patient, "Patient"); err != nil {
		return "", err
	}
	if author != patient {
		if err := ensureRole(ctx, author, "Doctor"); err != nil {
			return "", err
		}
		if b, _ := ctx.GetStub().GetState(consentKey(patient, author)); b == nil {
			return "", fmt.Errorf("NoConsent")
		}
	}
	id := ctx.GetStub().GetTxID()
	meta := RecordMeta{Patient: patient, Author: author, ContentHash: contentHash, Storage: storage, TxID: id}
	if err := putJSON(ctx, recordKey(id), meta); err != nil {
		return "", err
	}
	return id, ctx.GetStub().SetEvent("RecordAdded", []byte(id))
}

// AddRecordOnchain stores a base64-encoded ciphertext of at most MaxRecordLen bytes.
func (c *Contract) AddRecordOnchain(ctx contractapi.TransactionContextInterface, patient, contentHash, ciphertextB64 string) (string, error) {
	ct, err := base64.StdEncoding.DecodeString(ciphertextB64)
	if err != nil {
		return "", err
	}
	if len(ct) > MaxRecordLen {
		return "", fmt.Errorf("RecordTooLarge")
	}
	id, err := insertRecord(ctx, patient, contentHash, "OnChain")
	if err != nil {
		return "", err
	}
	return id, ctx.GetStub().PutState(ciphertextKey(id), ct)
}

// AddRecordOffchain stores only the content hash and a locator for an externally held record.
func (c *Contract) AddRecordOffchain(ctx contractapi.TransactionContextInterface, patient, contentHash, locator string) (string, error) {
	if len(locator) > MaxLocatorLen {
		return "", fmt.Errorf("LocatorTooLong")
	}
	id, err := insertRecord(ctx, patient, contentHash, "OffChain")
	if err != nil {
		return "", err
	}
	return id, ctx.GetStub().PutState(locatorKey(id), []byte(locator))
}

// ScheduleAppointment requests an appointment from the calling patient with a doctor.
func (c *Contract) ScheduleAppointment(ctx contractapi.TransactionContextInterface, doctor, reasonHash string, timeSlot uint64) (string, error) {
	me, err := caller(ctx)
	if err != nil {
		return "", err
	}
	if err := ensureRole(ctx, me, "Patient"); err != nil {
		return "", err
	}
	if err := ensureRole(ctx, doctor, "Doctor"); err != nil {
		return "", err
	}
	id := ctx.GetStub().GetTxID()
	return id, putJSON(ctx, appointmentKey(id), Appointment{Patient: me, Doctor: doctor, ReasonHash: reasonHash, TimeSlot: timeSlot, Status: "Requested"})
}

// EraseRecord removes a record from world state. Only the patient may do this. As on any
// blockchain, the transaction that wrote it stays in the block history.
func (c *Contract) EraseRecord(ctx contractapi.TransactionContextInterface, id string) error {
	me, err := caller(ctx)
	if err != nil {
		return err
	}
	b, err := ctx.GetStub().GetState(recordKey(id))
	if err != nil {
		return err
	}
	if b == nil {
		return fmt.Errorf("RecordNotFound")
	}
	var meta RecordMeta
	if err := json.Unmarshal(b, &meta); err != nil {
		return err
	}
	if meta.Patient != me {
		return fmt.Errorf("NotAuthorized")
	}
	for _, k := range []string{recordKey(id), ciphertextKey(id), locatorKey(id)} {
		if err := ctx.GetStub().DelState(k); err != nil {
			return err
		}
	}
	return nil
}

func main() {
	cc, err := contractapi.NewChaincode(&Contract{})
	if err != nil {
		panic(err)
	}
	if err := cc.Start(); err != nil {
		panic(err)
	}
}
