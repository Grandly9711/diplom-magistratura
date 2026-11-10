package podoutcome_test

import (
	"bytes"
	"encoding/json"
	"os"
	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/outcomecodec"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	preparation "pipeline-tool/internal/aprime/application/outcomepreparation"
	outcome "pipeline-tool/internal/aprime/application/podoutcome"
	"testing"
)

// TestPodOutcomeCodecGolden checks deterministic serialization of saved public
// lab bytes. This is a codec vector, not a current authority/crypto assessment.
func TestPodOutcomeCodecGolden(t *testing.T) {
	data, err := os.ReadFile("testdata/codec-document.json")
	if err != nil {
		t.Fatal(err)
	}
	var doc outcome.Document
	if json.Unmarshal(data, &doc) != nil {
		t.Fatal("codec document")
	}
	got, err := (outcomecodec.Codec{}).EncodePodOutcome(doc)
	if err != nil {
		t.Fatal(err)
	}
	want, err := os.ReadFile("testdata/frozen-outcome-v2.json")
	if err != nil || !bytes.Equal(got.Payload, bytes.TrimSpace(want)) {
		t.Fatal("exact v2 golden bytes changed", err)
	}
	data, err = os.ReadFile("testdata/frozen-outcome-v2-digests.json")
	if err != nil {
		t.Fatal(err)
	}
	var digests struct{ PayloadDigest, SigningInputDigest string }
	if json.Unmarshal(data, &digests) != nil {
		t.Fatal("digest vector")
	}
	pae, err := dsse.PAE(outcome.PayloadType, got.Payload)
	if err != nil || got.PayloadDigest != digests.PayloadDigest || got.SigningInputDigest != digests.SigningInputDigest || outcomecrypto.Digest(pae) != digests.SigningInputDigest {
		t.Fatal("v2 exact payload/PAE hashes changed")
	}
	if _, err = (outcomecodec.Codec{}).EncodeFrozen(preparation.Material{PayloadType: outcome.PayloadType, PredicateType: outcome.PredicateType, Digest: got.PayloadDigest, Statement: got.Payload}, got.Authority, got.AuthorityEnvelope, got.IssuedAt); err == nil {
		t.Fatal("v1 encoder accepted v2 profile")
	}
	if got.Authority.Policy.Version == freeze.AuthorityVersion {
		t.Fatal("v2 vector reused v1 policy")
	}
}
