package podoutcomeverify

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
	"path/filepath"

	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	"pipeline-tool/internal/aprime/application/outcomesign"
	verify "pipeline-tool/internal/aprime/application/podoutcomeverify"
)

const (
	registrationVersion      = "aprime-secureworkload-publication/v1"
	storeRegistrationVersion = "aprime-secureworkload-publication/v2"
	registrationLimit        = 8192
)

// registration pins the exact public inputs, including unsigned receipt metadata.
// Store enrollment also pins the Attempt export and original release bytes.
type registration struct {
	Version        string
	Binding        verify.PublicationBinding
	ConfigDigest   string
	ExpectedDigest string
	ReceiptDigest  string
	AttemptDigest  string `json:",omitempty"`
	ReleaseDigest  string `json:",omitempty"`
}

// publicationFiles holds the exact verification inputs captured from an operator-selected
// directory. The registration version determines whether the original Attempt and release
// exports accompany the configuration, expected work and signer receipt.
type publicationFiles struct {
	config, expected, receipt []byte
	attempt, release          []byte
	version                   string
}

func readPublicationFiles(dir, version string) (publicationFiles, error) {
	f := publicationFiles{version: version}
	var err error
	if f.config, err = file(filepath.Join(dir, "config.json"), configLimit); err != nil {
		return publicationFiles{}, err
	}
	if f.expected, err = file(filepath.Join(dir, "expected.json"), documentLimit); err != nil {
		return publicationFiles{}, err
	}
	if f.receipt, err = file(filepath.Join(dir, "receipt.json"), documentLimit); err != nil {
		return publicationFiles{}, err
	}
	if version == storeRegistrationVersion {
		if f.attempt, err = file(filepath.Join(dir, "attempt.json"), registrationLimit); err != nil {
			return publicationFiles{}, err
		}
		if f.release, err = ReadEnvelope(filepath.Join(dir, "release-envelope.json")); err != nil || len(f.release) == 0 {
			return publicationFiles{}, verify.ErrPublication
		}
	}
	return f, nil
}

func (f publicationFiles) registration(b verify.PublicationBinding) registration {
	m := registration{
		Version: f.version, Binding: b,
		ConfigDigest:   outcomecrypto.Digest(f.config),
		ExpectedDigest: outcomecrypto.Digest(f.expected),
		ReceiptDigest:  outcomecrypto.Digest(f.receipt),
	}
	if f.version == storeRegistrationVersion {
		m.AttemptDigest = outcomecrypto.Digest(f.attempt)
		m.ReleaseDigest = outcomecrypto.Digest(f.release)
	}
	return m
}

// fromStore takes the identity from the intake export and the issued envelope
// from the separate signer read. Neither file supplies the verifier's expectations.
func (f publicationFiles) fromStore(expected verify.Expected) (verify.PublicationBinding, outcomesign.Result, error) {
	var attempt verify.AdmittedAttempt
	var read outcomesign.HistoricalRead
	if strictjson.Decode(f.attempt, &attempt, registrationLimit) != nil ||
		strictjson.Decode(f.receipt, &read, documentLimit) != nil || !read.Historical || !read.Attestation.Replayed {
		return verify.PublicationBinding{}, outcomesign.Result{}, verify.ErrPublication
	}
	b, err := attempt.Bind(expected, read.Attestation, outcomecrypto.Digest(f.release))
	return b, read.Attestation, err
}

func (f publicationFiles) open(binding verify.PublicationBinding) (*verify.Publication, registration, error) {
	c, err := decodeConfig(f.config)
	if err != nil {
		return nil, registration{}, err
	}
	expected, err := decodeExpected(f.expected)
	if err != nil {
		return nil, registration{}, err
	}
	var receipt outcomesign.Result
	if f.version == storeRegistrationVersion {
		binding, receipt, err = f.fromStore(expected)
	} else {
		receipt, err = decodeSigningReceipt(f.receipt)
	}
	if err != nil {
		return nil, registration{}, err
	}
	p, cfg, err := Wiring(c)
	if err != nil {
		return nil, registration{}, err
	}
	v, err := verify.New(p, cfg)
	if err != nil {
		return nil, registration{}, err
	}
	publication, err := verify.NewPublication(binding, expected, v, receipt)
	return publication, f.registration(binding), err
}

// PrepareRegistration verifies an operator-selected target, expected work and
// signer export at the historical assessment time before emitting the manifest.
func PrepareRegistration(ctx context.Context, dir, bindingPath string, out io.Writer) error {
	if out == nil {
		return verify.ErrPublication
	}
	b, err := file(bindingPath, registrationLimit)
	if err != nil {
		return err
	}
	var binding verify.PublicationBinding
	if strictjson.Decode(b, &binding, registrationLimit) != nil {
		return verify.ErrPublication
	}
	return prepareRegistration(ctx, dir, registrationVersion, binding, out)
}

// PrepareStoreRegistration enrolls a publication only after the 037 Attempt,
// original release, 028 receipt and authenticated Pod outcome agree.
func PrepareStoreRegistration(ctx context.Context, dir string, out io.Writer) error {
	return prepareRegistration(ctx, dir, storeRegistrationVersion, verify.PublicationBinding{}, out)
}

func prepareRegistration(ctx context.Context, dir, version string, binding verify.PublicationBinding, out io.Writer) error {
	if out == nil {
		return verify.ErrPublication
	}
	f, err := readPublicationFiles(dir, version)
	if err != nil {
		return err
	}
	p, record, err := f.open(binding)
	if err != nil {
		return err
	}
	if _, err := p.Verify(ctx); err != nil {
		return err
	}
	var manifest bytes.Buffer
	if err := json.NewEncoder(&manifest).Encode(record); err != nil {
		return err
	}
	if manifest.Len() > registrationLimit {
		return verify.ErrPublication
	}
	_, err = manifest.WriteTo(out)
	return err
}

// OpenRegistration captures the public inputs for one enrollment. It checks
// the independent manifest pin and exact file bytes before opening trust paths.
// Callers verify the signed result through Publication.Verify on each use.
func OpenRegistration(dir, pin string) (*verify.Publication, error) {
	b, err := file(filepath.Join(dir, "registration.json"), registrationLimit)
	if err != nil {
		return nil, err
	}
	var m registration
	if outcomecrypto.Digest(b) != pin || strictjson.Decode(b, &m, registrationLimit) != nil {
		return nil, verify.ErrPublication
	}
	switch m.Version {
	case registrationVersion:
		// The original wire schema had exactly these five fields. Even empty
		// v2-specific fields must not be accepted under a v1 pin.
		var keys map[string]json.RawMessage
		if json.Unmarshal(b, &keys) != nil || len(keys) != 5 {
			return nil, verify.ErrPublication
		}
	case storeRegistrationVersion:
		if m.AttemptDigest == "" || m.ReleaseDigest == "" {
			return nil, verify.ErrPublication
		}
	default:
		return nil, verify.ErrPublication
	}
	f, err := readPublicationFiles(dir, m.Version)
	if err != nil {
		return nil, err
	}
	if f.registration(m.Binding) != m {
		return nil, verify.ErrPublication
	}
	p, checked, err := f.open(m.Binding)
	if err != nil {
		return nil, err
	}
	if checked != m {
		return nil, verify.ErrPublication
	}
	return p, nil
}

// RunRegistered emits the enrolled target, receipt time and verified historical
// outcome only after checking the DSSE against the provisioned trust profile.
func RunRegistered(ctx context.Context, dir, pin string, out io.Writer) error {
	if out == nil {
		return verify.ErrPublication
	}
	p, err := OpenRegistration(dir, pin)
	if err != nil {
		return err
	}
	result, err := p.Verify(ctx)
	if err != nil {
		return err
	}
	return json.NewEncoder(out).Encode(result)
}
