// Command fixture verifies proposal-only DSSE requests with an independently
// retained public key, then invokes the real product v2 codec. It has no DB,
// Kubernetes, signing key or dispatch capability. A crypto/setup failure cannot
// satisfy a negative policy case; output is public test metadata only.
package main

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"sort"
	"strings"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/executorcodec"
	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	"pipeline-tool/internal/aprime/application/executor"
	sig "pipeline-tool/internal/aprime/application/signature"
)

const payloadType = "application/vnd.aprime.proposed-running-pod.v2+json"

// retained holds the independently supplied namespace, workload and container names,
// owner annotation, image and schema digest for a Pod v2 template case. These are the
// expectations used to check the proposed body.
type retained struct {
	Namespace       string `json:"namespace"`
	Name            string `json:"name"`
	Container       string `json:"container"`
	OwnerAnnotation string `json:"ownerAnnotation"`
	OwnerRef        string `json:"ownerRef"`
	Image           string `json:"image"`
	SchemaDigest    string `json:"schemaDigest"`
}

// request pairs the proposed Kubernetes body with its signed fixture envelope. The
// harness checks authenticity and the product body profile separately so their outcomes
// can be compared.
type request struct{ Body, Envelope []byte }

// corpus fixes every expected fixture name without adding map/interface support
// to the production strict decoder. Unknown, duplicate and missing cases fail.
type corpus struct {
	Allowed      request `json:"allowed"`
	Token        request `json:"token-mount"`
	SA           request `json:"foreign-serviceaccount"`
	UID          request `json:"root-uid"`
	Privileged   request `json:"privileged"`
	HostPath     request `json:"hostpath"`
	HostNetwork  request `json:"hostNetwork"`
	HostPID      request `json:"hostPID"`
	HostIPC      request `json:"hostIPC"`
	Capabilities request `json:"extra-capability"`
	SecretVolume request `json:"secret-volume"`
	SecretEnv    request `json:"secret-env"`
	Image        request `json:"unregistered-image"`
	Resources    request `json:"resource-limit"`
	Replicas     request `json:"replica-limit"`
	Name         request `json:"foreign-name"`
	Namespace    request `json:"foreign-namespace"`
}

// result identifies the case and records signature verification, acceptance of the
// proposed body and its digest. A valid fixture signature alone cannot establish that the
// body met the product template rules.
type result struct {
	Case                            string
	SignatureVerified, BodyAccepted bool
	BodyDigest                      string
}

func read(path string, target any) error {
	data, err := os.ReadFile(path)
	if err != nil {
		return err
	}
	return strictjson.Decode(data, target, 3<<20)
}
func digest(data []byte) string {
	h := sha256.Sum256(data)
	return "sha256:" + hex.EncodeToString(h[:])
}

func run() error {
	if len(os.Args) != 4 {
		return fmt.Errorf("context/public-key/requests required")
	}
	var scope retained
	var data corpus
	if read(os.Args[1], &scope) != nil || read(os.Args[3], &data) != nil || scope.SchemaDigest != executorcodec.CreateV2SchemaDigest {
		return fmt.Errorf("fixture input refused")
	}
	requests := map[string]request{"allowed": data.Allowed, "token-mount": data.Token, "foreign-serviceaccount": data.SA, "root-uid": data.UID,
		"privileged": data.Privileged, "hostpath": data.HostPath, "hostNetwork": data.HostNetwork, "hostPID": data.HostPID, "hostIPC": data.HostIPC,
		"extra-capability": data.Capabilities, "secret-volume": data.SecretVolume, "secret-env": data.SecretEnv, "unregistered-image": data.Image,
		"resource-limit": data.Resources, "replica-limit": data.Replicas, "foreign-name": data.Name, "foreign-namespace": data.Namespace}
	key, err := observationcrypto.ReadPublicKey(os.Args[2])
	if err != nil {
		return err
	}
	parts := strings.Split(scope.Image, "@")
	if len(parts) != 2 {
		return fmt.Errorf("fixture image unpinned")
	}
	names := make([]string, 0, len(requests))
	for name := range requests {
		names = append(names, name)
	}
	sort.Strings(names)
	if len(names) != 17 {
		return fmt.Errorf("fixture inventory changed")
	}
	results := make([]result, 0, len(names))
	for _, name := range names {
		r := requests[name]
		if len(r.Body) == 0 || len(r.Envelope) == 0 {
			return fmt.Errorf("missing closed fixture: %s", name)
		}
		var envelope struct {
			PayloadType string `json:"payloadType"`
			Payload     []byte `json:"payload"`
			Signatures  []struct {
				KeyID string `json:"keyid"`
				Sig   []byte `json:"sig"`
			} `json:"signatures"`
		}
		if strictjson.Decode(r.Envelope, &envelope, 131072) != nil {
			return fmt.Errorf("closed envelope refused: %s", name)
		}
		verified, err := (dsse.Backend{}).Verify(context.Background(), r.Envelope, sig.Expected{PayloadType: payloadType, Digest: digest(envelope.Payload), PublicKey: key})
		if err != nil {
			return fmt.Errorf("actual signature failed: %s", name)
		}
		var binding struct {
			Profile      string `json:"profile"`
			SchemaDigest string `json:"schemaDigest"`
			BodyDigest   string `json:"bodyDigest"`
		}
		if strictjson.Decode(verified.Payload, &binding, 65536) != nil || binding.Profile != executor.TemplateBytesV2 || binding.SchemaDigest != scope.SchemaDigest || binding.BodyDigest != digest(r.Body) {
			return fmt.Errorf("signed binding mismatch: %s", name)
		}
		wire := executor.Wire{Namespace: scope.Namespace, Name: scope.Name, Container: scope.Container, OwnerAnnotation: scope.OwnerAnnotation, OwnerRef: scope.OwnerRef, ArtifactDigest: parts[1], Body: r.Body}
		accepted := executorcodec.ValidateCreateProfile(binding.Profile, wire) == nil
		results = append(results, result{name, true, accepted, digest(r.Body)})
		if accepted != (name == "allowed") {
			return fmt.Errorf("native body-policy oracle mismatch: %s", name)
		}
	}
	return json.NewEncoder(os.Stdout).Encode(results)
}
func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
