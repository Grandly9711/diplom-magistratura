// Command fixture issues test-only platform assertions from independently
// captured public facts. Signing keys live only in memory; public trust config
// is a separate fixture input to the real operator CLI, never a DB-derived root.
package main

import (
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	q "pipeline-tool/internal/aprime/application/platformqualification"
	sig "pipeline-tool/internal/aprime/application/signature"
	boot "pipeline-tool/internal/aprime/bootstrap/platformqualification"
)

// record describes one platform qualification test input and its expected verification
// outcome. The config and envelope identify the material to pass to the command, while
// ExpectedError and SignatureVerified state the fixture's expected observations.
type record struct {
	Name, Config, Envelope, ExpectedError string
	SignatureVerified                     bool
}

func digest(b []byte) string { h := sha256.Sum256(b); return "sha256:" + hex.EncodeToString(h[:]) }
func write(path string, v any) error {
	b, e := json.MarshalIndent(v, "", "  ")
	if e != nil {
		return e
	}
	return os.WriteFile(path, append(b, '\n'), 0600)
}
func run() error {
	if len(os.Args) != 3 {
		return fmt.Errorf("public-spec.json and fresh output directory required")
	}
	data, err := os.ReadFile(os.Args[1])
	if err != nil {
		return err
	}
	var spec q.Spec
	if strictjson.Decode(data, &spec, 65536) != nil {
		return fmt.Errorf("public facts rejected")
	}
	out := os.Args[2]
	if err = os.Mkdir(out, 0700); err != nil {
		return err
	}
	pub, key, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		return err
	}
	now := time.Now().UTC()
	a := q.Anchor{ControlDomainID: "qualification-test-domain", KeyID: "platform-fixture-root", Principal: "independent-platform-fixture", Purpose: "platform_qualification", Status: "active", TrustEpoch: 1, PublicKeyDigest: digest(pub), NotBefore: now.Add(-time.Minute), NotAfter: now.Add(time.Hour)}
	e := q.Expected{ControlDomainID: a.ControlDomainID, Binding: q.Binding{QualificationID: "running-pod-fixture", Revision: 1}, Spec: spec}
	keys := reflect.ValueOf(&e.SeparateKeys).Elem()
	for i := 0; i < keys.NumField(); i++ {
		p, _, failure := ed25519.GenerateKey(rand.Reader)
		if failure != nil {
			return failure
		}
		keys.Field(i).SetString(digest(p))
	}
	d := q.Document{Version: q.Version, QualificationID: e.Binding.QualificationID, ControlDomainID: e.ControlDomainID, AuthorityKeyID: a.KeyID, Principal: a.Principal, TrustEpoch: 1, Revision: 1, IssuedAt: now.Add(-time.Second), ExpiresAt: now.Add(90 * time.Second), Active: true, Spec: spec}
	var cases []record
	add := func(name string, doc q.Document, expected q.Expected, anchor q.Anchor, want string) error {
		payload, failure := json.Marshal(doc)
		if failure != nil {
			return failure
		}
		expected.Binding.PayloadDigest = digest(payload)
		envelope, failure := dsse.Sign(context.Background(), q.PayloadType, payload, "untrusted-key-hint", key)
		if failure != nil {
			return failure
		}
		if _, failure = (dsse.Backend{}).Verify(context.Background(), envelope, sig.Expected{PayloadType: q.PayloadType, Digest: digest(payload), PublicKey: pub}); failure != nil {
			return fmt.Errorf("real signature control failed: %s", name)
		}
		cfg := boot.Config{Version: "aprime-platform-verifier/v1", Anchor: anchor, PublicKey: pub, Expected: expected}
		if failure = write(filepath.Join(out, name+"-config.json"), cfg); failure != nil {
			return failure
		}
		if failure = os.WriteFile(filepath.Join(out, name+"-envelope.json"), envelope, 0600); failure != nil {
			return failure
		}
		cases = append(cases, record{name, name + "-config.json", name + "-envelope.json", want, true})
		return nil
	}
	if err = add("allowed", d, e, a, ""); err != nil {
		return err
	}
	var visit func(reflect.Value, []int, string) error
	visit = func(value reflect.Value, path []int, prefix string) error {
		for i := 0; i < value.NumField(); i++ {
			p := append(append([]int{}, path...), i)
			name := prefix + value.Type().Field(i).Name
			if value.Field(i).Kind() == reflect.Struct {
				if err := visit(value.Field(i), p, name+"-"); err != nil {
					return err
				}
				continue
			}
			copy := d
			field := reflect.ValueOf(&copy.Spec).Elem().FieldByIndex(p)
			old := field.String()
			next := old + "-foreign"
			if strings.HasPrefix(old, "sha256:") {
				next = "sha256:" + strings.Repeat("f", 64)
				if next == old {
					next = "sha256:" + strings.Repeat("e", 64)
				}
			} else if strings.Contains(name, "UID") {
				next = "ffffffff-ffff-ffff-ffff-ffffffffffff"
			} else if name == "Target-Image" {
				next = "foreign.example.test/same-content@" + spec.Target.ArtifactDigest
			}
			field.SetString(next)
			if err := add("foreign-"+name, copy, e, a, q.ErrClaims.Error()); err != nil {
				return err
			}
		}
		return nil
	}
	if err = visit(reflect.ValueOf(spec), nil, ""); err != nil {
		return err
	}
	for _, name := range []string{"revoked", "expired", "future", "long-lease", "wrong-epoch", "wrong-revision", "reused-artifact-root"} {
		copy, expected := d, e
		want := q.ErrClaims.Error()
		switch name {
		case "revoked":
			copy.Active = false
		case "expired":
			copy.ExpiresAt = now
			want = q.ErrTime.Error()
		case "future":
			copy.IssuedAt = now.Add(time.Minute)
			want = q.ErrTime.Error()
		case "long-lease":
			copy.ExpiresAt = copy.IssuedAt.Add(121 * time.Second)
			want = q.ErrTime.Error()
		case "wrong-epoch":
			copy.TrustEpoch++
		case "wrong-revision":
			copy.Revision++
		case "reused-artifact-root":
			expected.SeparateKeys.Artifact = a.PublicKeyDigest
			want = q.ErrTrust.Error()
		}
		if err = add(name, copy, expected, a, want); err != nil {
			return err
		}
	}
	return write(filepath.Join(out, "cases.json"), cases)
}
func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
